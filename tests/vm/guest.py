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
    ghost=backend.config/"ghostty"
    ghost_config=ghost/"config"
    original_ghost=b"font-size = 16\nbackground = 123456\nforeground = ffffff\n"
    def effective_ghost():
        output=subprocess.check_output(["/usr/bin/ghostty","+show-config"],text=True,timeout=20)
        return {k.strip():v.strip() for line in output.splitlines() if "=" in line and not line.lstrip().startswith("#") for k,v in [line.split("=",1)]}
    def ghost_color(key):
        return effective_ghost().get(key,"").casefold().lstrip("#")
    def pid(unit):
        return subprocess.check_output(["/usr/bin/systemctl","--user","show",unit,"--property=MainPID","--value"],text=True,timeout=10).strip()
    if not state.exists():
        log("Prepare an actual extra secondary panel in the disposable Plasma session")
        baseline=hash_system()
        ghost.mkdir(exist_ok=True)
        ghost_config.write_bytes(original_ghost)
        assert ghost_color("background")=="123456"
        subprocess.run(["/usr/bin/systemctl","--user","start","app-com.mitchellh.ghostty.service"],check=True,timeout=30)
        subprocess.run(["/usr/bin/ghostty","+new-window"],check=True,timeout=30)
        QTest.qWait(2500)
        ghostpid=pid("app-com.mitchellh.ghostty.service")
        assert int(ghostpid)>0,ghostpid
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
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            QTest.mouseClick(window.apply,Qt.LeftButton);wait_idle(window)
        log(window.status.text())
        assert backend.journal() is not None and backend.session.active()
        assert "aplicado" in window.status.text().lower()
        assert set(existing)<=set(panel_values())
        assert panel_values()[secondary].get("location")==original.get("location")
        assert panel_widgets(secondary)==widgets
        assert hash_system()==baseline
        log("REAL_PLASMA_APPLY_PASS")
        log("REAL_SECONDARY_PANEL_PASS")
        plasma_before=pid("plasma-plasmashell.service")
        backup=backend.journal()
        assert window.ghostty_apply.isEnabled()
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            QTest.mouseClick(window.ghostty_apply,Qt.LeftButton);wait_idle(window)
        log(window.status.text())
        assert "aplicada" in window.status.text() and "recargado" in window.status.text(),window.status.text()
        assert pid("plasma-plasmashell.service")==plasma_before
        assert pid("app-com.mitchellh.ghostty.service")==ghostpid
        assert ghost_color("background")=="071813"
        assert ghost_color("foreground")=="e0f6ec"
        assert float(effective_ghost()["font-size"])==16
        updated=backend.journal()
        assert {k:updated[0][k] for k in backup[0]}==backup[0]
        assert {k:updated[1][k] for k in backup[1]}==backup[1]
        assert updated[0]["ghostty/config"]==original_ghost
        log("REAL_GHOSTTY_GUI_RELOAD_PASS")
        window.hide();QTest.qWait(1200);stage("ghostty");window.show()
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
        assert ghost_config.read_bytes()==original_ghost
        assert ghost_color("background")=="123456"
        log("REAL_GHOSTTY_RESTORE_PERSISTENCE_PASS")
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
    assert ghost_color("background")=="071813"
    assert ghost_color("foreground")=="e0f6ec"
    assert float(effective_ghost()["font-size"])==16
    log("REAL_GHOSTTY_PERSISTENCE_PASS")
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
    assert ghost_config.read_bytes()==original_ghost
    assert ghost_color("background")=="123456"
    log("REAL_GHOSTTY_RESTORE_PASS")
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
