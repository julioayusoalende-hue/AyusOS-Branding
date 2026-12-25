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
    assert os.getuid()!=0 and Path("/etc/ayusos-branding-lab").read_text().strip()=="disposable-ci-vm"
    assert subprocess.check_output(["/usr/bin/systemd-detect-virt"],text=True).strip() in {"kvm","qemu"}
    assert "ID=arch" in Path("/etc/os-release").read_text()
    qa=QApplication(["AyusOS Branding VM lab"])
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
    log("PLASMA_REAL_SESSION="+os.environ.get("XDG_CURRENT_DESKTOP","")+" "+os.environ.get("XDG_SESSION_TYPE",""))
    log(subprocess.check_output(["/usr/bin/plasmashell","--version"],text=True).strip())
    log(subprocess.check_output(["/usr/bin/pacman","-Q","ayusos-branding"],text=True).strip())
    baseline=hash_system()
    before_layout=Config((backend.config/LAYOUT).read_bytes())
    original_panels={g:before_layout.vals(g) for g in before_layout.groups if before_layout.vals(g).get("plugin")=="org.kde.panel"}
    assert original_panels, "Default Plasma panel missing"
    window=Window(backend);window.show();QTest.qWait(600)
    assert window.apply.isEnabled(),window.status.text()
    window.gallery.setCurrentIndex(window.gallery.findData("madrid-gran-via"))
    window.variant.setCurrentIndex(window.variant.findData("oscuro"))
    window.panel.setChecked(True)
    window.hide();QTest.qWait(700);stage("before");window.show();QTest.qWait(400)
    # Only the consent dialog is simulated; the real UI, QThread, engine,
    # systemd user service and configuration files are used end to end.
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        QTest.mouseClick(window.apply,Qt.LeftButton)
        wait_idle(window)
    log(window.status.text())
    assert backend.session.active() and backend.journal() is not None
    assert "aplicado" in window.status.text().lower(),window.status.text()
    current=Config((backend.config/"kdeglobals").read_bytes())
    assert current.vals("General")["ColorScheme"]==SCHEME
    assert current.vals("KDE")["LookAndFeelPackage"]==THEME
    assert current.vals("Icons")["Theme"]==ICON
    assert b"org.ayusos.branding.madrid-gran-via" in (backend.config/LAYOUT).read_bytes()
    after=Config((backend.config/LAYOUT).read_bytes())
    assert set(original_panels)<=set(after.groups), "Existing panel lost"
    assert hash_system()==baseline,"System/package state changed"
    log("REAL_PLASMA_APPLY_PASS")
    window.hide();QTest.qWait(1500);stage("applied");window.show();QTest.qWait(400)
    # Accept ordinary restore only. If a later-changes warning appears, decline
    # exact restore to surface the issue, leaving the snapshot intact for diagnosis.
    replies=iter([QMessageBox.Yes,QMessageBox.Cancel])
    with patch.object(QMessageBox,"question",side_effect=lambda *a,**k:next(replies,QMessageBox.Cancel)):
        QTest.mouseClick(window.restore,Qt.LeftButton)
        wait_idle(window)
    log(window.status.text())
    assert backend.session.active() and backend.journal() is None,window.status.text()
    assert "recuperó" in window.status.text().lower()
    restored=Config((backend.config/LAYOUT).read_bytes())
    assert set(original_panels)<=set(restored.groups)
    assert hash_system()==baseline,"System/package state changed"
    log("REAL_PLASMA_RESTORE_PASS")
    window.hide();QTest.qWait(1500);stage("restored")
    post("/result",{"ok":True,"log":LOG})
    window.close()

try:
    main()
except Exception:
    log(traceback.format_exc())
    try:post("/result",{"ok":False,"log":LOG})
    except Exception:pass
    raise
