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
    post("/stage/"+name,{"stage":name})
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
        # A later unrelated user setting must survive a relogin and restoration.
        subprocess.run(["/usr/bin/kwriteconfig6","--file","kdeglobals","--group","BrandingLab","--key","UnrelatedMarker","preserve"],check=True,timeout=20)
        session=subprocess.check_output(["/usr/bin/loginctl","show-user","lab","-p","Display","--value"],text=True).strip()
        assert session and subprocess.check_output(["/usr/bin/loginctl","show-session",session,"-p","Name","--value"],text=True).strip()=="lab"
        state.write_text(json.dumps({"phase":"applied","baseline":baseline,"secondary":secondary,"panel":original,"widgets":widgets,"session":session,"log":LOG}))
        window.hide();QTest.qWait(1200);stage("applied")
        # SDDM's disposable fixture has Relogin=true. The second autostart
        # invocation proves a genuinely new graphical login, not just shell restart.
        subprocess.run(["/usr/bin/loginctl","terminate-session",session],check=False,timeout=20)
        return
    record=json.loads(state.read_text())
    if record.get("phase")=="complete":return
    assert record["phase"]=="applied"
    LOG.extend(record["log"])
    new_session=subprocess.check_output(["/usr/bin/loginctl","show-user","lab","-p","Display","--value"],text=True).strip()
    assert new_session and new_session!=record["session"],(record["session"],new_session)
    assert backend.journal() is not None
    current=Config((backend.config/"kdeglobals").read_bytes())
    assert current.vals("General")["ColorScheme"]==SCHEME
    assert current.vals("BrandingLab")["UnrelatedMarker"]=="preserve"
    assert panel_values()[record["secondary"]].get("location")==record["panel"].get("location")
    assert panel_widgets(record["secondary"])==record["widgets"]
    log("REAL_PLASMA_PERSISTENCE_PASS")
    window=Window(backend);window.show();QTest.qWait(500)
    assert window.restore.isEnabled()
    replies=iter([QMessageBox.Yes,QMessageBox.Cancel])
    with patch.object(QMessageBox,"question",side_effect=lambda *a,**k:next(replies,QMessageBox.Cancel)):
        QTest.mouseClick(window.restore,Qt.LeftButton);wait_idle(window)
    log(window.status.text())
    assert backend.session.active() and backend.journal() is None,window.status.text()
    assert "recuperó" in window.status.text().lower()
    assert Config((backend.config/"kdeglobals").read_bytes()).vals("BrandingLab")["UnrelatedMarker"]=="preserve"
    assert panel_values()[record["secondary"]].get("location")==record["panel"].get("location")
    assert panel_widgets(record["secondary"])==record["widgets"]
    assert hash_system()==record["baseline"]
    log("REAL_PLASMA_RESTORE_PASS")
    state.write_text(json.dumps({"phase":"complete","log":LOG}))
    window.hide();QTest.qWait(1200);stage("restored")
    post("/result",{"ok":True,"distro":"arch","log":LOG})
    window.close()

try:
    main()
except Exception:
    log(traceback.format_exc())
    try:post("/result",{"ok":False,"log":LOG})
    except Exception:pass
    raise
