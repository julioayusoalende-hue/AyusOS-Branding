# SPDX-License-Identifier: GPL-3.0-or-later
"""Real Plasma session lab: only runs in the specifically prepared disposable VM."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import urllib.request
from unittest.mock import patch

# Load the exact installed, Python-minor-independent package in the VM.
sys.path.insert(0,"/usr/lib/ayusos-branding")
from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtGui import QIcon
from ayusos_branding.core import Branding, Config, LAYOUT, SHELL, SCHEME, THEME, ICON
from ayusos_branding.gui import Window

BASE="http://10.0.2.2:8765"
LOG=[]

def log(msg):
    LOG.append(str(msg))
    print(msg,flush=True)

def post(path, value):
    req=urllib.request.Request(BASE+path,data=json.dumps(value).encode(),method="POST",
                               headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=10) as res:
        assert res.status==200

def stage(name):
    post("/stage/"+name,{"stage":name,"log":LOG})
    for _ in range(90):
        try:
            with urllib.request.urlopen(BASE+"/ack/"+name,timeout=2) as res:
                if res.status==200:return
        except OSError:pass
        QTest.qWait(500)
    raise RuntimeError("Host did not acknowledge "+name)

def wait_idle(window):
    if window.job is None:return
    loop=QEventLoop();timer=QTimer();timer.setSingleShot(True)
    timer.timeout.connect(loop.quit);window.job.finished.connect(loop.quit);timer.start(180000)
    if window.job is not None:loop.exec()
    timer.stop();QApplication.processEvents()
    assert window.job is None, "Worker timeout"

def hash_system():
    return {f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in ("/etc/os-release","/etc/pacman.conf")}|{
        "packages":hashlib.sha256(subprocess.check_output(["/usr/bin/pacman","-Q"])).hexdigest()}

def main():
    assert os.getuid()!=0 and Path("/etc/ayusos-branding-lab").read_text().strip()=="disposable-ci-vm:arch"
    assert subprocess.check_output(["/usr/bin/systemd-detect-virt"],text=True).strip() in {"kvm","qemu"}
    assert "ID=arch" in Path("/etc/os-release").read_text()
    qa=QApplication(["AyusOS Branding persistence VM lab"])
    backend=Branding()
    for _ in range(180):
        try:
            backend.session.compatible()
            file=backend.config/LAYOUT
            if backend.session.active() and file.is_file() and b"Containments" in file.read_bytes():
                break
        except Exception as exc:err=exc
        QTest.qWait(1000)
    else: raise RuntimeError("Plasma session failed to become ready: "+str(locals().get("err","no layout")))
    def effective_kde(group,key):
        return subprocess.check_output(["/usr/bin/kreadconfig6","--file","kdeglobals","--group",group,"--key",key,"--default","ABSENT"],text=True,timeout=10).strip()
    state=Path.home()/".branding-vm-persistence.json"
    def panel_values():
        doc=Config((backend.config/LAYOUT).read_bytes())
        return {g:doc.vals(g) for g in doc.groups if doc.vals(g).get("plugin")=="org.kde.panel"}
    def panel_widgets(group):
        doc=Config((backend.config/LAYOUT).read_bytes())
        return {g:doc.vals(g).get("plugin") for g in doc.groups
                if g.startswith(group+"][Applets][") and doc.vals(g).get("plugin")}
    if not state.exists():
        log("Prepare an actual extra secondary panel in the disposable Plasma session")
        baseline=hash_system()
        effective_before={g+"/"+k:effective_kde(g,k) for g,k in (("General","ColorScheme"),("KDE","LookAndFeelPackage"),("Icons","Theme"),("General","AccentColor"))}
        log("ORIGINAL_EFFECTIVE="+str(effective_before))
        existing=panel_values()
        assert existing
        script='var panel = new Panel; panel.location = "top"; panel.height = 32; panel.addWidget("org.kde.plasma.digitalclock"); print(panel.id);'
        result=subprocess.run(["/usr/bin/qdbus6","org.kde.plasmashell","/PlasmaShell","org.kde.PlasmaShell.evaluateScript",script],check=True,capture_output=True,text=True,timeout=20)
        log("PANEL_SCRIPT="+result.stdout.strip())
        for _ in range(60):
            after=panel_values()
            new=set(after)-set(existing)
            if len(new)==1:
                secondary=next(iter(new))
                widgets=panel_widgets(secondary)
                if "org.kde.plasma.digitalclock" in widgets.values():
                    break
            QTest.qWait(1000)
        else: raise RuntimeError("Secondary panel and clock configuration did not appear: "+str(Config((backend.config/LAYOUT).read_bytes()).groups.keys()))
        original=after[secondary]
        assert "org.kde.plasma.digitalclock" in widgets.values(),widgets
        log("SECONDARY_PANEL="+secondary+" "+str(original))
        window=Window(backend);window.show();QTest.qWait(500)
        assert window.apply.isEnabled(),window.status.text()
        window.panel.setChecked(True)
        window.gallery.setCurrentIndex(window.gallery.findData("madrid-gran-via"))
        window.hide();QTest.qWait(700);stage("before");window.show();QTest.qWait(400)
        # Reproduce an already-applied 0.1.2 installation using the exact
        # published old package in an isolated import directory. The system
        # has 0.1.3 installed, and we exercise its actual update-icons button.
        old=subprocess.run([sys.executable,"-I","-c","import sys; sys.path.insert(0,'/opt/ayusos-old/usr/lib/ayusos-branding'); from ayusos_branding.core import Branding; from ayusos_branding import __version__; assert __version__=='0.1.2'; print(Branding().apply(panel=True,slug='madrid-gran-via'))"],check=True,capture_output=True,text=True,timeout=180)
        log("ORIGINAL_012_APPLIED="+old.stdout.strip())
        theme=backend.data/"icons"/ICON
        assert not (theme/"48x48/places/inode-directory.svg").exists()
        assert not (theme/"48x48/apps/org.kde.dolphin.svg").exists()
        # Plasma writes its layout asynchronously after the legacy app
        # restarts the shell. Wait for writes to settle before comparing.
        QTest.qWait(8000)
        journal=(backend.state/"active.json").read_bytes()
        def config_bytes():
            return {k:(backend.config/k).read_bytes() for k in backend.journal()[0] if (backend.config/k).is_file()}
        for _ in range(10):
            configs=config_bytes()
            QTest.qWait(2000)
            if config_bytes()==configs:break
        else:raise RuntimeError("Plasma settings not settled before migration")
        window.refresh_status()
        assert window.icons.isEnabled(),window.status.text()
        QTest.mouseClick(window.icons,Qt.LeftButton);wait_idle(window)
        log(window.status.text())
        assert "actualizados" in window.status.text().lower(),window.status.text()
        assert (backend.state/"active.json").read_bytes()==journal
        after_configs=config_bytes()
        if after_configs!=configs:
            import difflib
            for key in configs:
                if configs[key]!=after_configs.get(key):
                    log("CONFIG_DIFF:"+key+"\n"+"\n".join(difflib.unified_diff(configs[key].decode(errors="replace").splitlines(),after_configs[key].decode(errors="replace").splitlines())))
        assert after_configs==configs
        assert (theme/"48x48/places/inode-directory.svg").is_file()
        assert (theme/"48x48/apps/org.kde.dolphin.svg").is_file()
        log("REAL_012_ICON_MIGRATION_PASS")
        assert backend.journal() is not None and backend.session.active()
        assert "actualizados" in window.status.text().lower()
        assert set(existing)<=set(panel_values())
        assert panel_values()[secondary].get("location")==original.get("location")
        assert panel_widgets(secondary)==widgets
        assert hash_system()==baseline
        log("REAL_PLASMA_APPLY_PASS")
        log("REAL_SECONDARY_PANEL_PASS")
        # Record actual file and effective KConfig before and after the
        # unrelated preference is set, to distinguish a product regression
        # from a later KDE writer or a test assumption.
        def kde_state(label):
            raw=(backend.config/"kdeglobals").read_text()
            effective=subprocess.run(["/usr/bin/kreadconfig6","--file","kdeglobals","--group","General","--key","ColorScheme","--default","ABSENT"],capture_output=True,text=True,timeout=10)
            log(label+"="+repr(raw)+" EFFECTIVE="+effective.stdout.strip())
        kde_state("AFTER_APPLY")
        assert Config((backend.config/"kdeglobals").read_bytes()).vals("General").get("ColorScheme")==SCHEME
        # A later unrelated user setting must survive a relogin and restoration.
        subprocess.run(["/usr/bin/kwriteconfig6","--file","kdeglobals","--group","BrandingLab","--key","UnrelatedMarker","preserve"],check=True,timeout=20)
        kde_state("AFTER_UNRELATED")
        assert Config((backend.config/"kdeglobals").read_bytes()).vals("General").get("ColorScheme")==SCHEME
        boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        state.write_text(json.dumps({"phase":"applied","baseline":baseline,"effective_before":effective_before,"secondary":secondary,"panel":original,"widgets":widgets,"boot_id":boot_id,"log":LOG}))
        window.hide();QTest.qWait(1200);stage("applied")
        # The disposable guest's root-owned path unit performs a normal clean
        # reboot only after this marker, never on a user's machine.
        os.sync()
        (Path.home()/".branding-vm-reboot").touch()
        return
    record=json.loads(state.read_text())
    if record.get("phase")=="complete":return
    if record.get("phase")=="restored":
        LOG.extend(record["log"])
        boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        assert boot_id!=record["restored_boot_id"]
        actual={g+"/"+k:effective_kde(g,k) for g,k in (("General","ColorScheme"),("KDE","LookAndFeelPackage"),("Icons","Theme"),("General","AccentColor"))}
        assert actual==record["effective_before"],(actual,record["effective_before"])
        assert backend.journal() is None
        assert Config((backend.config/"kdeglobals").read_bytes()).vals("BrandingLab")["UnrelatedMarker"]=="preserve"
        assert panel_widgets(record["secondary"])==record["widgets"]
        assert panel_values()[record["secondary"]].get("location")==record["panel"].get("location")
        assert hash_system()==record["baseline"]
        log("REAL_RESTORATION_PERSISTENCE_PASS")
        state.write_text(json.dumps({"phase":"complete","log":LOG}))
        stage("recovered")
        post("/result",{"ok":True,"distro":"arch","log":LOG})
        return
    assert record["phase"]=="applied"
    LOG.extend(record["log"])
    new_boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    assert new_boot_id and new_boot_id!=record["boot_id"],(record["boot_id"],new_boot_id)
    log("VERIFIED_NEW_BOOT_ID="+new_boot_id)
    assert backend.journal() is not None
    current=Config((backend.config/"kdeglobals").read_bytes())
    effective=subprocess.run(["/usr/bin/kreadconfig6","--file","kdeglobals","--group","General","--key","ColorScheme","--default","ABSENT"],capture_output=True,text=True,timeout=10)
    log("AFTER_REBOOT="+repr((backend.config/"kdeglobals").read_text())+" EFFECTIVE="+effective.stdout.strip())
    # KDE removes explicit values when they match the look-and-feel defaults.
    # Check its actual resolved values instead of requiring a redundant line.
    assert effective.stdout.strip()==SCHEME
    assert effective_kde("KDE","LookAndFeelPackage")==record["effective_before"]["KDE/LookAndFeelPackage"]
    assert effective_kde("Icons","Theme")==ICON
    assert effective_kde("General","AccentColor")=="0,0,0,0"
    assert effective_kde("General","ColorSchemeHash")==hashlib.sha1((backend.data/"color-schemes"/(SCHEME+".colors")).read_bytes()).hexdigest()
    assert current.vals("Colors:Window").get("BackgroundNormal")=="32,35,38"
    log("EFFECTIVE_KDE_SCHEME_PERSISTED")
    assert current.vals("BrandingLab")["UnrelatedMarker"]=="preserve"
    assert panel_values()[record["secondary"]].get("location")==record["panel"].get("location")
    assert panel_widgets(record["secondary"])==record["widgets"]
    log("REAL_PLASMA_PERSISTENCE_PASS")
    # Verify actual rendered icons with the effective theme in a fresh KDE
    # session, not merely the existence of SVG files.
    log("QT_ICON_THEME="+QIcon.themeName())
    assert QIcon.themeName()==ICON,QIcon.themeName()
    for icon_name in ("folder","inode-directory","user-home","folder-documents","folder-open","org.kde.dolphin","dolphin"):
        for size in (32,48,64):
            icon=QIcon.fromTheme(icon_name)
            assert not icon.isNull(),icon_name
            img=icon.pixmap(size,size).toImage()
            pixels={img.pixelColor(x,y).name() for y in range(img.height()) for x in range(img.width()) if img.pixelColor(x,y).alpha()>200}
            assert "#16a085" in pixels or "#12806a" in pixels,(icon_name,size,sorted(pixels))
            assert not {"#5294e2","#4877b1","#127bdc","#1f6394"} & pixels,(icon_name,size)
        log("REAL_ICON_TEAL:"+icon_name)
    for name in ("Documents","Games","Proyectos"):
        (Path.home()/name).mkdir(exist_ok=True)
    subprocess.Popen(["/usr/bin/dolphin","--new-window",str(Path.home())],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    QTest.qWait(5000)
    stage("icons")
    log("REAL_DOLPHIN_ICON_THEME_PASS")
    window=Window(backend);window.show();QTest.qWait(500)
    assert window.restore.isEnabled()
    replies=iter([QMessageBox.Yes,QMessageBox.Cancel])
    with patch.object(QMessageBox,"question",side_effect=lambda *a,**k:next(replies,QMessageBox.Cancel)):
        QTest.mouseClick(window.restore,Qt.LeftButton);wait_idle(window)
    log(window.status.text())
    assert backend.session.active() and backend.journal() is None,window.status.text()
    assert "recuperó" in window.status.text().lower()
    restored_effective={g+"/"+k:effective_kde(g,k) for g,k in (("General","ColorScheme"),("KDE","LookAndFeelPackage"),("Icons","Theme"),("General","AccentColor"))}
    log("RESTORED_EFFECTIVE="+str(restored_effective))
    assert restored_effective==record["effective_before"],(restored_effective,record["effective_before"])
    assert Config((backend.config/"kdeglobals").read_bytes()).vals("BrandingLab")["UnrelatedMarker"]=="preserve"
    assert panel_values()[record["secondary"]].get("location")==record["panel"].get("location")
    assert panel_widgets(record["secondary"])==record["widgets"]
    assert hash_system()==record["baseline"]
    log("REAL_PLASMA_RESTORE_PASS")
    record.update(phase="restored",restored_boot_id=new_boot_id,log=LOG)
    state.write_text(json.dumps(record))
    window.hide();QTest.qWait(1200);stage("restored")
    os.sync()
    (Path.home()/".branding-vm-reboot").touch()
    window.close()

try:
    main()
except Exception:
    log(traceback.format_exc())
    try:post("/result",{"ok":False,"log":LOG})
    except Exception:pass
    raise
