# SPDX-License-Identifier: GPL-3.0-or-later
"""User-level Plasma 6 settings transaction. No system or package-manager writes."""
from __future__ import annotations

import base64
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

ASSETS = Path(__file__).parent / "assets"
THEME = "org.ayusos.branding.desktop"
ICON = "AyusOSBranding"
SCHEME = "AyusOSBranding"
LAYOUT = "plasma-org.kde.plasma.desktop-appletsrc"
SHELL = "plasmashellrc"
STYLE_FILES = ("kdeglobals", "kwinrc", "breezerc", "kcminputrc", "plasmarc")
GHOSTTY_CONFIGS = ("ghostty/config.ghostty", "ghostty/config")
FILES = frozenset((*STYLE_FILES, LAYOUT, SHELL, *GHOSTTY_CONFIGS))
GHOSTTY_BEGIN = b"# BEGIN AyusOS Branding palette"
GHOSTTY_END = b"# END AyusOS Branding palette"
GHOSTTY_INCLUDE = b"config-file = themes/AyusOSBranding"
UNIT = "plasma-plasmashell.service"
MAX = 16 * 1024 * 1024
FONT = "Noto Sans,11,-1,5,50,0,0,0,0,0"
DESKTOPS = {"org.kde.plasma.folder", "org.kde.desktopcontainment", "org.kde.plasma.desktopcontainment"}
COLLECTION = {
    "cumbre-de-jade": "Cumbre de Jade",
    "madrid-gran-via": "Madrid · Gran Vía",
    "anillo-de-bruma": "Anillo de Bruma",
    "blason-ayuso": "Blasón de Ayuso",
    "costa-del-flysch": "Costa del Flysch",
    "falla-de-jade": "Falla de Jade",
    "lavanda-de-la-alcarria": "Lavanda de la Alcarria",
    "patio-de-azahar": "Patio de Azahar",
    "pulso-de-terminal": "Pulso de Terminal",
    "teide-de-obsidiana": "Teide de Obsidiana",
    "tempestad": "Tempestad del Atlántico",
    "templario": "El templario de Ayuso",
}
DIMENSIONS = {k: ("3840x2160" if k == "cumbre-de-jade" else "1672x941" if k in {"anillo-de-bruma","falla-de-jade"} else "2560x1440") for k in COLLECTION}


class BrandingError(RuntimeError):
    pass


class Conflict(BrandingError):
    pass


def jsonbytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def group_key(line):
    if not line or line.lstrip().startswith(("#", ";")) or "=" not in line:
        return None
    return line.split("=", 1)[0]


class Config:
    """Small conservative KConfig reader; retain unrelated lines and nested groups."""

    def __init__(self, value):
        self.groups = {"": []}
        current = ""
        if value is not None:
            try:
                content = value.decode("utf-8", "strict")
            except UnicodeError as exc:
                raise BrandingError("Configuración que no utiliza UTF-8.") from exc
            if "\x00" in content:
                raise BrandingError("Configuración no válida.")
            for line in content.splitlines():
                if line.startswith("[") and line.endswith("]"):
                    current = line[1:-1]
                    if current in self.groups:
                        raise BrandingError("Grupo de configuración duplicado.")
                    self.groups[current] = []
                else:
                    self.groups[current].append(line)

    def vals(self, name):
        vals = {}
        for line in self.groups.get(name, []):
            key = group_key(line)
            if key is not None:
                if key in vals:
                    raise BrandingError("Clave de configuración duplicada: " + key)
                vals[key] = line.split("=", 1)[1]
        return vals

    def change(self, name, values):
        if any("[$" in k for k in self.vals(name)) or any(g.startswith(name+"][$") for g in self.groups):
            # KConfig immutable/deletion markers must not be bypassed.
            raise BrandingError("La configuración incluye claves protegidas o especiales.")
        old = self.groups.get(name, [])
        out = []
        values = dict(values)
        for line in old:
            key = group_key(line)
            if key in values:
                new = values.pop(key)
                if new is not None:
                    out.append(key + "=" + new)
            else:
                out.append(line)
        out.extend(k + "=" + v for k, v in values.items() if v is not None)
        if out or name in self.groups:
            self.groups[name] = out

    def to_bytes(self):
        return "".join(("[{}]\n".format(s) if s else "") +
                       "".join(l+"\n" for l in lines)
                       for s, lines in self.groups.items()).encode()


def restore_merge(before, after, now):
    """Three-way restoration. Revert only values this app changed; refuse conflicts."""
    if now == after:
        return before
    if now == before:
        return now
    old, applied, current = Config(before), Config(after), Config(now)
    for section in old.groups.keys() | applied.groups.keys():
        a = old.vals(section)
        b = applied.vals(section)
        c = current.vals(section)
        changes = {}
        for key in a.keys() | b.keys():
            if a.get(key) == b.get(key):
                continue
            if c.get(key) == b.get(key):
                changes[key] = a.get(key)
            elif c.get(key) != a.get(key):
                raise Conflict("Se modificó después: " + section + "/" + key)
        if changes:
            current.change(section, changes)
        if section not in old.groups and not current.vals(section):
            # Remove only empty groups created by us; preserve new comments.
            if not any(x.strip() for x in current.groups.get(section, [])):
                current.groups.pop(section, None)
    if before is None and not any(current.groups.values()):
        return None
    return current.to_bytes()


def ghostty_append(before):
    """Add only a managed include after existing settings and includes."""
    raw = before or b""
    try:
        raw.decode("utf-8", "strict")
    except UnicodeError as exc:
        raise BrandingError("Configuración Ghostty no UTF-8.") from exc
    if b"\x00" in raw or GHOSTTY_BEGIN in raw or GHOSTTY_END in raw:
        raise BrandingError("Configuración Ghostty no válida o bloque AyusOS ajeno a la copia.")
    newline = b"\r\n" if b"\r\n" in raw and raw.count(b"\n")==raw.count(b"\r\n") else b"\n"
    sep = newline if raw and not raw.endswith(b"\n") else b""
    return raw + sep + newline.join((GHOSTTY_BEGIN, GHOSTTY_INCLUDE, GHOSTTY_END, b""))


def ghostty_restore(before, after, now):
    """Remove only our exact managed block, preserving edits made elsewhere."""
    if now == after:
        return before
    if now == before:
        return now
    if now is None:
        # The user removed their file after applying the palette.
        return None
    original = before or b""
    if after != ghostty_append(before):
        raise Conflict("Copia Ghostty no válida.")
    # Use the include block itself, without the separator for a no-EOL
    # original. Keep any unrelated new lines rather than deleting them.
    block = after[len(original):]
    if original and not original.endswith(b"\n"):
        block = block.lstrip(b"\r\n")
    if now.count(block) == 1 and now.count(GHOSTTY_BEGIN) == 1 and now.count(GHOSTTY_END) == 1:
        result = now.replace(block, b"", 1)
        if before is None and not result:
            return None
        return result
    if GHOSTTY_BEGIN not in now and GHOSTTY_END not in now and GHOSTTY_INCLUDE not in now:
        return now
    raise Conflict("Se modificó el bloque Ghostty de AyusOS después de aplicarlo.")


def safe_dir(path, home, create=True):
    """Require regular owned directories under this account; refuse symlink parents."""
    path, home = Path(path), Path(home)
    if not path.is_absolute() or path != Path(os.path.normpath(path)) or home not in (path, *path.parents):
        raise BrandingError("Las rutas de usuario deben estar dentro de la carpeta personal.")
    if not home.is_dir() or home.is_symlink() or home.stat().st_uid != os.getuid():
        raise BrandingError("Carpeta personal no válida.")
    cursor = home
    for part in path.relative_to(home).parts:
        cursor = cursor / part
        try:
            st = cursor.lstat()
        except FileNotFoundError:
            if not create:
                continue
            cursor.mkdir(mode=0o700)
            st = cursor.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            raise BrandingError("Ruta no estándar o enlazada: " + str(cursor))
    return path


def read_regular(path, limit=MAX):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1 or st.st_size > limit:
            raise BrandingError("Archivo no estándar: " + str(path.name))
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(limit+1)
        if len(data) > limit:
            raise BrandingError("Archivo demasiado grande.")
        return data
    finally:
        os.close(fd)


def atomic(path, value):
    previous = read_regular(path)
    if value is None:
        if previous is not None:
            path.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(value)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(), stat.S_IMODE(path.stat(follow_symlinks=False).st_mode) if previous is not None else 0o600)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def encode(files):
    return {k: None if v is None else base64.b64encode(v).decode("ascii") for k,v in files.items()}


def decode(files):
    if not isinstance(files, dict) or not files.keys() <= FILES or not files:
        raise BrandingError("Copia con rutas no válidas.")
    result = {}
    for k, v in files.items():
        try:
            val = None if v is None else base64.b64decode(v, validate=True)
        except (ValueError,TypeError) as exc:
            raise BrandingError("Copia dañada.") from exc
        if val is not None and len(val) > MAX:
            raise BrandingError("Copia demasiado grande.")
        result[k] = val
    return result


def pack_record(before, after, status="prepared"):
    payload = jsonbytes({"version":1,"status":status,"before":encode(before),"after":encode(after)})
    record=jsonbytes({"sha256":digest(payload), "payload":base64.b64encode(payload).decode("ascii")})
    if len(record)>MAX: raise BrandingError("La copia de ajustes supera el tamaño permitido.")
    return record


def unpack_record(value):
    if value is None:
        return None
    try:
        outer = json.loads(value)
        payload = base64.b64decode(outer["payload"], validate=True)
        if digest(payload) != outer["sha256"]:
            raise BrandingError("Copia dañada.")
        record = json.loads(payload)
        if record["version"] != 1 or record["status"] not in {"prepared","applied"}:
            raise BrandingError("Copia incompatible.")
        before, after = decode(record["before"]), decode(record["after"])
        if before.keys() != after.keys():
            raise BrandingError("Copia incompleta.")
        return before, after, record["status"]
    except (ValueError,TypeError,KeyError) as exc:
        raise BrandingError("Copia no válida.") from exc


class Session:
    @staticmethod
    def run(*cmd, timeout=40):
        return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout)

    def compatible(self, restoring=False, theme=False):
        if os.geteuid() == 0:
            raise BrandingError("Ejecuta la aplicación como tu usuario habitual, nunca como root.")
        try:
            distro = {}
            for line in Path("/etc/os-release").read_text().splitlines():
                if "=" in line:
                    k,v=line.split("=",1)
                    distro[k]=v.strip('"')
            ids = {distro.get("ID","").casefold(), *distro.get("ID_LIKE","").casefold().split()}
            if not ids & {"arch","cachyos","manjaro","endeavouros","garuda","ayusos","archlinux"}:
                raise BrandingError("Esta versión requiere una distribución basada en Arch.")
            kde = os.environ.get("XDG_CURRENT_DESKTOP","").casefold().split(":")
            if "kde" not in kde and os.environ.get("KDE_FULL_SESSION") != "true":
                raise BrandingError("Abre la aplicación dentro de tu sesión KDE Plasma.")
            version = self.run("/usr/bin/plasmashell","--version",timeout=10).stdout
            if not re.search(r"\b6\.\d+",version):
                raise BrandingError("Se necesita KDE Plasma 6.")
            if theme and not restoring and not Path("/usr/share/icons/Papirus-Dark/index.theme").is_file():
                raise BrandingError("Falta Papirus Dark. Instala papirus-icon-theme desde tu gestor de software.")
        except (OSError,subprocess.SubprocessError) as err:
            raise BrandingError("No se pudo verificar Plasma 6.") from err

    def active(self):
        return subprocess.run(["/usr/bin/systemctl","--user","is-active","--quiet",UNIT],
                              capture_output=True,timeout=10).returncode == 0

    def stop(self):
        self.run("/usr/bin/systemctl","--user","stop",UNIT)
        if self.active():
            raise BrandingError("Plasma no se ha detenido; no se modificará su configuración.")

    def start(self):
        try:
            self.run("/usr/bin/systemctl","--user","start",UNIT)
        except subprocess.CalledProcessError:
            # Several consecutive, explicitly authorized restarts (including
            # recovery after an interrupted transaction) can hit the systemd
            # start limiter. Reset only this exact user service, once, and
            # only if systemd itself identifies that specific result.
            result=self.run("/usr/bin/systemctl","--user","show",UNIT,"--property=Result","--value")
            if result.stdout.strip()!="start-limit-hit":
                raise
            self.run("/usr/bin/systemctl","--user","reset-failed",UNIT)
            self.run("/usr/bin/systemctl","--user","start",UNIT)
        if not self.active():
            raise BrandingError("No se pudo comprobar el reinicio de Plasma.")

    def reload_ghostty(self):
        unit = "app-com.mitchellh.ghostty.service"
        try:
            if subprocess.run(["/usr/bin/systemctl","--user","is-active","--quiet",unit],
                              capture_output=True,timeout=5).returncode == 0:
                self.run("/usr/bin/systemctl","--user","reload",unit,timeout=10)
                return True
        except (OSError,subprocess.SubprocessError):
            pass
        return False

    def refresh(self):
        # Best effort only. Some applications cache their palette until next login.
        if Path("/usr/bin/qdbus6").is_file():
            try:
                self.run("/usr/bin/qdbus6","org.kde.KWin","/KWin","org.kde.KWin.reconfigure",timeout=5)
            except (OSError,subprocess.SubprocessError):
                pass


class Branding:
    def __init__(self, home=None, config=None, data=None, state=None, session=None):
        self.home = Path(home or Path.home()).resolve()
        self.config = Path(config or os.environ.get("XDG_CONFIG_HOME") or self.home/".config")
        self.data = Path(data or os.environ.get("XDG_DATA_HOME") or self.home/".local/share")
        self.state = Path(state or os.environ.get("XDG_STATE_HOME") or self.home/".local/state")/"ayusos-branding"
        self.session = session or Session()

    def ensure(self, path, create=True):
        return safe_dir(path, self.home, create)

    def journal(self):
        self.ensure(self.state, False)
        return unpack_record(read_regular(self.state/"active.json", limit=MAX*4))

    @contextlib.contextmanager
    def lock(self):
        if os.getuid() == 0:
            raise BrandingError("No se permite ejecutar como root.")
        self.ensure(self.state)
        fd = os.open(self.state/"operation.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1:
                raise BrandingError("Bloqueo no válido.")
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise BrandingError("Hay otra operación de apariencia en curso.") from exc
            yield
        finally:
            os.close(fd)

    def capture(self, names):
        self.ensure(self.config)
        result={}
        for n in sorted(names):
            if n not in FILES:raise BrandingError("Archivo fuera del alcance permitido.")
            self.ensure((self.config/n).parent,False)
            result[n]=read_regular(self.config/n)
        return result

    def write_configs(self, values):
        self.ensure(self.config)
        if not values.keys() <= FILES:
            raise BrandingError("Archivo fuera del alcance permitido.")
        for n,v in values.items():
            self.ensure((self.config/n).parent,v is not None)
            atomic(self.config/n,v)

    def asset(self, name):
        manifest=json.loads((ASSETS/"manifest.json").read_text())
        if name not in manifest:
            raise BrandingError("Recurso desconocido.")
        value=(ASSETS/name).read_bytes()
        if digest(value)!=manifest[name]:
            raise BrandingError("Recurso visual alterado o dañado: "+name)
        return value

    def asset_index(self):
        """Keep a private ledger of resource bytes installed by Branding."""
        self.ensure(self.state)
        raw=read_regular(self.state/"assets.json",limit=1024*1024)
        if raw is None:return {}
        try:
            values=json.loads(raw)
            if (not isinstance(values,dict) or len(values)>2048
                or any(not isinstance(k,str) or not isinstance(v,str)
                       or not re.fullmatch(r"[a-f0-9]{64}",v) for k,v in values.items())):
                raise ValueError("invalid ledger")
            return values
        except (ValueError,TypeError) as err:
            raise BrandingError("Registro de recursos no válido; se conservarán tus archivos.") from err

    def install(self, path, content):
        self.ensure(path.parent)
        relative=path.relative_to(self.home).as_posix()
        ledger=self.asset_index()
        old=read_regular(path)
        # Exact previously installed bytes may be replaced by a newer reviewed
        # resource. Never override an unknown or personally edited resource.
        if old is not None and old!=content and ledger.get(relative)!=digest(old):
            raise BrandingError("Ya existe un recurso personal diferente: "+path.name)
        if old!=content:
            atomic(path,content)
        new=digest(content)
        if ledger.get(relative)!=new:
            ledger[relative]=new
            atomic(self.state/"assets.json",jsonbytes(ledger))

    def install_icon_assets(self, papirus=None):
        """Overlay only reviewed Papirus icon names in the user-owned theme."""
        papirus=Path(papirus or "/usr/share/icons/Papirus").resolve()
        icons=self.data/"icons"/ICON
        entries={}
        directories={}
        def source(rel,name):
            try:
                resolved=(papirus/rel/(name+".svg")).resolve(strict=True)
                if papirus not in resolved.parents or not resolved.is_file() or resolved.stat().st_size>512*1024:
                    return None
                value=resolved.read_bytes()
                if b"<svg" not in value: return None
                return value
            except OSError:
                return None
        def put(rel,name,value,context):
            if value is not None:
                entries[icons/rel/(name+".svg")]=value
                directories[rel]=context
        def teal(value, colors):
            if value is None:return None
            # Recolour only the reviewed palette tokens, not arbitrary SVG
            # properties, and retain emblem, outline, and other artwork.
            for old,new in colors:
                value=re.sub(re.escape(old),lambda _:new,value,flags=re.I)
            return value
        place_colors=((b"#4877b1",b"#12806a"),(b"#5294e2",b"#16a085"),(b"#1d344f",b"#0c4237"))
        dolphin_colors=((b"#1f6394",b"#12806a"),(b"#127bdc",b"#16a085"))
        for size in (16,22,24,32,48,64):
            rel=f"{size}x{size}/places"
            for alias,suffix in (("folder",""),("inode-directory",""),("folder-documents","-documents"),("folder-download","-download"),("folder-music","-music"),("folder-pictures","-pictures"),("folder-videos","-videos"),("folder-publicshare","-publicshare"),("folder-templates","-templates"),("user-desktop","-desktop"),("folder-open","-open"),("folder-remote","-remote")):
                put(rel,alias,source(rel,"folder-teal"+suffix),"Places")
            for alias in ("user-home","folder-visiting"):
                put(rel,alias,teal(source(rel,alias),place_colors),"Places")
            apprel=f"{size}x{size}/apps"
            dolphin=teal(source(apprel,"org.kde.dolphin"),dolphin_colors)
            for alias in ("org.kde.dolphin","dolphin"):
                put(apprel,alias,dolphin,"Applications")
        index="[Icon Theme]\nName=AyusOS Branding · Papirus Teal\nInherits=Papirus-Dark,Papirus,breeze-dark,hicolor\nFollowsColorScheme=true\nDirectories="+",".join(["128x128/apps",*directories])+"\n\n[128x128/apps]\nSize=128\nType=Scalable\nMinSize=16\nMaxSize=256\nContext=Applications\n"
        for rel,context in directories.items():
            index+=f"\n[{rel}]\nSize={rel.split('x')[0]}\nContext={context}\nType=Fixed\n"
        entries[icons/"128x128/apps/ayusos-inicio.png"]=self.asset("ayusos-inicio.png")
        entries[icons/"index.theme"]=index.encode()
        # Check every existing resource before replacing any. Personal edits
        # and files outside the existing ownership ledger remain untouched.
        ledger=self.asset_index()
        for path,content in entries.items():
            self.ensure(path.parent)
            old=read_regular(path)
            if old is not None and old!=content and ledger.get(path.relative_to(self.home).as_posix())!=digest(old):
                raise BrandingError("Ya existe un recurso personal diferente: "+path.name)
        for path,content in entries.items(): self.install(path,content)

    def can_update_icons(self):
        record=self.journal()
        if record is None or record[2]!="applied":return False
        after=record[1].get("kdeglobals")
        if after is None or Config(after).vals("Icons").get("Theme")!=ICON:return False
        self.ensure(self.config,False)
        current=read_regular(self.config/"kdeglobals")
        return current is not None and Config(current).vals("Icons").get("Theme")==ICON

    def update_icons(self):
        """Update only owned icon assets; preserve the original restore journal."""
        self.session.compatible(theme=True)
        with self.lock():
            if not self.can_update_icons():
                raise BrandingError("El tema de iconos AyusOS Branding no está activo.")
            self.install_icon_assets()
        return "Iconos AyusOS actualizados. Cierra y vuelve a iniciar sesión para renovar los iconos que KDE tenga en caché."

    def install_assets(self, theme, wallpaper, slug, variant, ghostty):
        self.ensure(self.data)
        if theme:
            palette=self.asset("AyusOSRolling.colors").replace(b"ColorScheme=AyusOSRolling",b"ColorScheme=AyusOSBranding")
            self.install(self.data/"color-schemes"/(SCHEME+".colors"),palette)
            self.install_icon_assets()
            base=self.data/"plasma/look-and-feel"/THEME
            self.install(base/"metadata.json",jsonbytes({"KPackageStructure":"Plasma/LookAndFeel","KPlugin":{"Id":THEME,"Name":"AyusOS Branding","Description":"Identidad visual de AyusOS para Plasma 6","Authors":[{"Name":"AyusOS"}],"License":"GPL-3.0-or-later","Version":"0.1.4"}}))
            self.install(base/"contents/colors",palette)
            defaults=self.asset("upstream-defaults").decode().replace("AyusOSRolling","AyusOSBranding").replace("Theme=AyusOS\n","Theme=AyusOSBranding\n")
            # Leave wallpaper and cursors to explicit selections; never run upstream layout scripts.
            defaults=re.sub(r"\[Wallpaper\]\n[^\[]*","",defaults)
            defaults=re.sub(r"\[kcminputrc\]\[Mouse\]\n[^\[]*","",defaults)
            self.install(base/"contents/defaults",defaults.encode())
            self.install(base/"contents/previews/fullscreenpreview.jpg",self.asset("desktop-preview.jpg"))
        image = None
        if wallpaper:
            package=self.data/"wallpapers"/("org.ayusos.branding."+slug)
            self.install(package/"metadata.json",jsonbytes({"KPlugin":{"Id":"org.ayusos.branding."+slug,"Name":"AyusOS · "+COLLECTION[slug],"License":"GPL-3.0-or-later","Authors":[{"Name":"AyusOS"}]}}))
            for which,folder in (("claro","images"),("oscuro","images_dark")):
                self.install(package/"contents"/folder/(DIMENSIONS[slug]+".jpg"),self.asset("wallpapers/"+slug+"-"+which+".jpg"))
            image=(package/"contents"/("images_dark" if variant=="oscuro" else "images")/(DIMENSIONS[slug]+".jpg")).as_uri()
        if ghostty:
            # The fixed palette contains colors only; activation is journaled separately.
            self.install(self.config/"ghostty/themes/AyusOSBranding",self.asset("ghostty-AyusOS"))
        return image

    def ghostty_config_name(self):
        # Ghostty loads config.ghostty and then legacy config, if both exist.
        # Use the later existing file; a new legacy config works across versions.
        values=self.capture(GHOSTTY_CONFIGS)
        if values["ghostty/config"] is not None:return "ghostty/config"
        if values["ghostty/config.ghostty"] is not None:return "ghostty/config.ghostty"
        return "ghostty/config"

    def ghostty_feedback(self):
        reload_fn=getattr(self.session,"reload_ghostty",None)
        if reload_fn and reload_fn():
            return "Ghostty recargado sin cerrar terminales."
        return "La paleta se aplicará al abrir Ghostty; si está abierto, pulsa Ctrl+Mayús+, para recargar."

    def apply_ghostty(self):
        """Apply Ghostty alone, also extending an already active Plasma journal."""
        self.session.compatible()
        with self.lock():
            raw=read_regular(self.state/"active.json",limit=MAX*4)
            record=unpack_record(raw)
            if record and record[2]!="applied":
                raise BrandingError("Hay una operación interrumpida; restaura primero la copia.")
            before,after=({},{}) if record is None else (dict(record[0]),dict(record[1]))
            name=self.ghostty_config_name()
            tracked=set(before)&set(GHOSTTY_CONFIGS)
            if tracked:
                if tracked!={name}:
                    raise Conflict("Cambió el archivo activo de Ghostty; restaura primero la apariencia.")
                now=self.capture((name,))[name]
                if now!=after[name]:
                    original=before[name] or b""
                    block=after[name][len(original):]
                    if original and not original.endswith(b"\n"):block=block.lstrip(b"\r\n")
                    if now is None or now.count(block)!=1 or now.count(GHOSTTY_BEGIN)!=1 or now.count(GHOSTTY_END)!=1:
                        raise Conflict("Cambió el bloque de Ghostty; restaura antes de volver a aplicarlo.")
                self.install(self.config/"ghostty/themes/AyusOSBranding",self.asset("ghostty-AyusOS"))
                return "Paleta AyusOS aplicada. "+self.ghostty_feedback()
            now=self.capture((name,))[name]
            proposed=ghostty_append(now)
            self.install(self.config/"ghostty/themes/AyusOSBranding",self.asset("ghostty-AyusOS"))
            before[name],after[name]=now,proposed
            atomic(self.state/"active.json",pack_record(before,after))
            try:
                # Reject concurrent edits between capture and write.
                if self.capture((name,))[name]!=now:
                    raise Conflict("Ghostty cambió durante la operación.")
                self.write_configs({name:proposed})
                atomic(self.state/"active.json",pack_record(before,after,"applied"))
            except Exception:
                current=self.capture((name,))[name]
                if current==proposed:self.write_configs({name:now})
                # Preserve the prior Plasma backup, if any.
                atomic(self.state/"active.json",raw)
                raise
            return "Paleta AyusOS aplicada. "+self.ghostty_feedback()

    def prepare(self, before, theme, wallpaper, panel, image, cursor=False, fonts=False):
        docs={n:Config(value) for n,value in before.items() if n not in GHOSTTY_CONFIGS}
        if theme:
            glob=docs["kdeglobals"]
            # Apply the complete palette as individual appearance settings.
            # Do not switch LookAndFeelPackage: Plasma's startup would then
            # regenerate kdedefaults and unrelated defaults beyond our journal.
            palette=self.asset("AyusOSRolling.colors").replace(b"ColorScheme=AyusOSRolling",b"ColorScheme=AyusOSBranding")
            source=Config(palette)
            for group in source.groups:
                if group.startswith(("Colors:","ColorEffects:")):
                    glob.change(group,{**{k:None for k in glob.vals(group)},**source.vals(group)})
            # The scheme itself contains the AyusOS teal accent. A transparent
            # QColor selects the scheme's own accent instead of asking Plasma
            # to tint/recalculate it. ColorSchemeHash is KDE's SHA-1 fingerprint
            # of the exact installed scheme, not a security checksum.
            gl={"ColorScheme":SCHEME,"AccentColor":"0,0,0,0",
                "ColorSchemeHash":hashlib.sha1(palette).hexdigest(),
                "shadeSortColumn":source.vals("General")["shadeSortColumn"]}
            if fonts:
                gl.update(font=FONT,menuFont=FONT,toolBarFont=FONT,smallestReadableFont=FONT,fixed=FONT.replace("Sans","Sans Mono"))
            glob.change("General",gl)
            glob.change("KDE",{"widgetStyle":"Breeze","contrast":source.vals("KDE")["contrast"]})
            glob.change("Icons",{"Theme":ICON})
            glob.change("WM",source.vals("WM"))
            if fonts: glob.change("WM",{"activeFont":FONT})
            docs["kwinrc"].change("org.kde.kdecoration2",{"library":"org.kde.breeze","theme":"Breeze","BorderSizeAuto":"true"})
            docs["breezerc"].change("Common",{"ShadowColor":"23,133,91","ShadowSize":"ShadowMedium","ShadowStrength":"255","OutlineEnabled":"true"})
            docs["plasmarc"].change("Theme",{"name":"default"})
            if cursor: docs["kcminputrc"].change("Mouse",{"cursorTheme":"capitaine"})
        if wallpaper or panel:
            desk=docs[LAYOUT]
            bases=[g for g in desk.groups if re.fullmatch(r"Containments\]\[\d+",g)]
            desktops=[g for g in bases if desk.vals(g).get("plugin") in DESKTOPS]
            if wallpaper:
                if not desktops: raise BrandingError("No se encontró un escritorio Plasma compatible.")
                for g in desktops:
                    desk.change(g,{"wallpaperplugin":"org.kde.image"})
                    desk.change(g+"][Wallpaper][org.kde.image][General",{"Image":image,"PreviewImage":image,"FillMode":"2"})
            if panel:
                panels=[g for g in bases if desk.vals(g).get("plugin")=="org.kde.panel"]
                if not panels: raise BrandingError("No se encontró un panel Plasma compatible.")
                # Select at most one main panel on each identified screen.
                # Moving all panels to the same edge would make them overlap.
                per_screen={}
                for g in panels:
                    screen=desk.vals(g).get("lastScreen","")
                    if screen.isdecimal():
                        per_screen.setdefault(screen,[]).append(g)
                if not per_screen:
                    raise BrandingError("No se pudo identificar la pantalla de los paneles.")
                primary=[]
                for groups in per_screen.values():
                    # Prefer an existing bottom panel; never move another panel
                    # to an already occupied edge. Leave extra panels untouched.
                    chosen=min(groups,key=lambda g:(desk.vals(g).get("location")!="4",int(g.split("][")[1])))
                    primary.append(chosen)
                for g in primary:
                    # Preserve every widget, launcher, activity and screen association.
                    desk.change(g,{"location":"4","formfactor":"2"})
                    ident=g.split("][")[1]
                    shell=docs[SHELL]
                    shell.change("PlasmaViews][Panel "+ident,{"floating":"1"})
                    shell.change("PlasmaViews][Panel "+ident+"][Defaults",{"thickness":"44"})
                    for applet in list(desk.groups):
                        if re.fullmatch(re.escape(g)+r"\]\[Applets\]\[\d+",applet) and desk.vals(applet).get("plugin")=="org.kde.plasma.kickoff" and theme:
                            desk.change(applet+"][Configuration][General",{"icon":"ayusos-inicio","switchCategoryOnHover":"true"})
        result={n:d.to_bytes() for n,d in docs.items()}
        # Do not create empty files or rewrite unchanged documents.
        for n,d in docs.items():
            if d.groups==Config(before[n]).groups: result[n]=before[n]
        for n,value in before.items():
            if n in GHOSTTY_CONFIGS:result[n]=ghostty_append(value)
        return result

    def apply(self, *, theme=True, wallpaper=True, panel=False, slug="cumbre-de-jade", variant="oscuro", ghostty=False):
        if slug not in COLLECTION or variant not in {"claro","oscuro"} or not any((theme,wallpaper,panel,ghostty)):
            raise BrandingError("Selección no válida.")
        if ghostty and not any((theme,wallpaper,panel)):
            return self.apply_ghostty()
        self.session.compatible(theme=theme)
        with self.lock():
            if self.journal() is not None:
                raise BrandingError("Restaura primero la apariencia anterior para conservar la copia inicial.")
            if not self.session.active():
                raise BrandingError("No se encontró el servicio activo de Plasma 6. No se cambiará nada.")
            # Make available only named resources; no system directories or existing custom resources overwritten.
            image=self.install_assets(theme,wallpaper,slug,variant,ghostty)
            names=(set(STYLE_FILES) if theme else set())|({LAYOUT} if wallpaper or panel else set())|({SHELL} if panel else set())
            if ghostty:
                names.add(self.ghostty_config_name())
            cursor=Path("/usr/share/icons/capitaine/cursors").is_dir()
            fonts=Path("/usr/share/fonts/noto").is_dir()
            self.prepare(self.capture(names),theme,wallpaper,panel,image,cursor,fonts)
            stopped=False
            before=after=None
            try:
                self.session.stop();stopped=True
                before=self.capture(names)
                after=self.prepare(before,theme,wallpaper,panel,image,cursor,fonts)
                changes={n for n in names if before[n]!=after[n]}
                before={n:before[n] for n in changes}
                after={n:after[n] for n in changes}
                if not changes:
                    self.session.start();stopped=False
                    return "La apariencia seleccionada ya estaba aplicada."
                atomic(self.state/"active.json",pack_record(before,after))
                self.write_configs(after)
                self.session.start();stopped=False
                atomic(self.state/"active.json",pack_record(before,after,"applied"))
            except Exception:
                # Restore the snapshot on any write/start failure. Keep the journal if recovery fails.
                try:
                    if before and after:
                        if not stopped and self.session.active(): self.session.stop();stopped=True
                        self.write_configs(before)
                    if stopped or not self.session.active(): self.session.start()
                    if before and after: atomic(self.state/"active.json",None)
                except Exception:
                    raise BrandingError("Operación interrumpida. Se conservó la copia para recuperar Plasma.")
                raise
            self.session.refresh()
            message="Aspecto AyusOS aplicado. Algunas ventanas se actualizarán al cerrar y volver a iniciar sesión."
            if ghostty:message+=" "+self.ghostty_feedback()
            return message

    def restore(self, exact=False):
        self.session.compatible(restoring=True)
        with self.lock():
            record=self.journal()
            if record is None: raise BrandingError("No existe una copia anterior.")
            before,after,status=record
            plasma=any(k not in GHOSTTY_CONFIGS for k in before)
            ghostty=any(k in GHOSTTY_CONFIGS for k in before)
            stopped=False
            current=None
            writing=False
            restored=False
            try:
                if plasma and self.session.active():
                    self.session.stop();stopped=True
                current=self.capture(before.keys())
                target=before if exact else {k:(ghostty_restore if k in GHOSTTY_CONFIGS else restore_merge)(before[k],after[k],current[k]) for k in before}
                # Save the post-branding config before any recovery, even exact restore.
                atomic(self.state/("restore-"+str(time.time_ns())+".json"),pack_record(current,target))
                writing=True
                self.write_configs(target)
                restored=True
                if plasma:self.session.start();stopped=False
                atomic(self.state/"active.json",None)
            except Conflict:
                if plasma and (stopped or not self.session.active()): self.session.start()
                raise
            except Exception as error:
                if restored:
                    # All intended preferences were written. A later service
                    # failure must NOT re-apply the branded configuration.
                    # Retain the journal for a subsequent recovery attempt.
                    detail=getattr(error,"stderr",None) or str(error)
                    detail=" ".join(str(detail).split())[:400]
                    raise BrandingError("La apariencia anterior está escrita, pero no se pudo confirmar el reinicio de Plasma. Se conservó la copia para reintentar. "+detail) from error
                try:
                    if writing and current is not None:
                        if plasma and self.session.active(): self.session.stop();stopped=True
                        self.write_configs(current)
                    if plasma and (stopped or not self.session.active()): self.session.start()
                except Exception as backup_error:
                    detail=getattr(backup_error,"stderr",None) or str(backup_error)
                    detail=" ".join(str(detail).split())[:400]
                    raise BrandingError("No se pudo completar la recuperación. Se conservó la copia anterior. "+detail) from backup_error
                raise
            if plasma:self.session.refresh()
            message="Se recuperó la apariencia anterior. Los recursos de AyusOS quedan disponibles sin estar activos."
            if ghostty:message+=" "+self.ghostty_feedback()
            return message
