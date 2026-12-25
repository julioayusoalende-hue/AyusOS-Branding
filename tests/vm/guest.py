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
    assert os.getuid()!=0
    marker=Path("/etc/ayusos-branding-lab").read_text().strip()
    assert marker.startswith("disposable-ci-vm:")
    distro=marker.split(":",1)[1]
    assert distro in {"arch","cachyos","endeavouros","manjaro"}
    assert subprocess.check_output(["/usr/bin/systemd-detect-virt"],text=True).strip() in {"kvm","qemu"}
    ids=dict(line.split("=",1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    assert ids["ID"].strip('"')==distro,(distro,ids.get("ID"))
    log("VERIFIED_GUEST_DISTRO="+distro)
    log("PYTHON_RUNTIME="+sys.version.split()[0])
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
    def effective_kde(group,key):
        return subprocess.check_output(["/usr/bin/kreadconfig6","--file","kdeglobals","--group",group,"--key",key,"--default","ABSENT"],text=True,timeout=10).strip()
    keys=(("General","ColorScheme"),("KDE","LookAndFeelPackage"),("Icons","Theme"),("General","AccentColor"))
    effective_before={g+"/"+k:effective_kde(g,k) for g,k in keys}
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
    assert effective_kde("KDE","LookAndFeelPackage")==effective_before["KDE/LookAndFeelPackage"]
    assert effective_kde("General","AccentColor")=="0,0,0,0"
    assert effective_kde("General","ColorSchemeHash")==hashlib.sha1((backend.data/"color-schemes"/(SCHEME+".colors")).read_bytes()).hexdigest()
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
    effective_restored={g+"/"+k:effective_kde(g,k) for g,k in keys}
    assert effective_restored==effective_before,(effective_before,effective_restored)
    log("REAL_PLASMA_RESTORE_PASS")
    window.hide();QTest.qWait(1500);stage("restored")
    if distro=="arch":
        # Interrupt the real engine precisely after it has written the preferences
        # and persisted its journal, but before restarting the real Plasma service.
        # This instrumentation exists only in this throwaway VM test.
        script = """
import os,sys
sys.path.insert(0,"/usr/lib/ayusos-branding")
from ayusos_branding.core import Branding
b=Branding()
write=b.write_configs
def interrupt(values):
    write(values)
    os._exit(79)
b.write_configs=interrupt
b.apply(theme=True,wallpaper=True,panel=False,slug="templario",variant="claro")
"""
        interrupted=subprocess.run([sys.executable,"-I","-c",script],timeout=180)
        assert interrupted.returncode==79,("Expected artificial interruption",interrupted.returncode)
        assert backend.journal() is not None, "Pending recovery journal missing"
        assert not backend.session.active(), "Interruption did not leave the intended service state"
        log("REAL_PLASMA_INTERRUPTION_RECORDED")
        # A fresh process uses the public CLI entry point to recover the real
        # session, no direct invocation of a test-only restoration path.
        recovered=subprocess.run(["/usr/bin/ayusos-branding","restaurar","--confirmar"],capture_output=True,text=True,timeout=180)
        log("RECOVERY_CLI_RC="+str(recovered.returncode))
        log("RECOVERY_CLI_STDOUT="+recovered.stdout.strip())
        log("RECOVERY_CLI_STDERR="+recovered.stderr.strip())
        if recovered.returncode!=0:
            # Result diagnostics are only from this disposable lab session.
            for cmd in (["/usr/bin/systemctl","--user","status","plasma-plasmashell.service","--no-pager"],
                        ["/usr/bin/systemctl","--user","show","plasma-plasmashell.service","-p","Result","-p","ActiveState","-p","SubState","-p","NRestarts","-p","StartLimitBurst","-p","StartLimitIntervalUSec"],
                        ["/usr/bin/journalctl","--user","-u","plasma-plasmashell.service","--no-pager","-n","80"]):
                info=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
                log("RECOVERY_DIAG="+info.stdout[-16000:]+" "+info.stderr[-1000:])
        assert recovered.returncode==0, recovered.stderr
        assert backend.session.active() and backend.journal() is None
        assert hash_system()==baseline
        assert {g+"/"+k:effective_kde(g,k) for g,k in keys}==effective_before
        log("REAL_PLASMA_INTERRUPTION_RECOVERY_PASS")
        QTest.qWait(1200);stage("recovered")
    post("/result",{"ok":True,"distro":distro,"log":LOG})
    window.close()

try:
    main()
except Exception:
    log(traceback.format_exc())
    try:post("/result",{"ok":False,"log":LOG})
    except Exception:pass
    raise
