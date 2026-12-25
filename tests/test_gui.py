# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the real Qt window with a disposable user-settings lab, not a Plasma session."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QEventLoop,QTimer
from ayusos_branding.gui import Window
from ayusos_branding.core import Branding, Config, LAYOUT, SHELL, SCHEME
from test_core import Session, KDE_BYTES, LAYOUT_BYTES, SHELL_BYTES

class GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qa=QApplication.instance() or QApplication(["AyusOS Branding test"])
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.home=Path(self.temp.name)
        cfg=self.home/".config";cfg.mkdir()
        (cfg/"kdeglobals").write_bytes(KDE_BYTES)
        (cfg/LAYOUT).write_bytes(LAYOUT_BYTES)
        (cfg/SHELL).write_bytes(SHELL_BYTES)
        self.branding=Branding(home=self.home,config=cfg,data=self.home/".local/share",state=self.home/".local/state",session=Session())
        self.window=Window(self.branding,verify=False)
        self.window.show()
        QTest.qWait(100)
    def tearDown(self):
        self.wait_idle()
        self.window.close()
        self.temp.cleanup()
    def wait_idle(self):
        job=self.window.job
        if job is None: return
        loop=QEventLoop()
        deadline=QTimer()
        deadline.setSingleShot(True)
        deadline.timeout.connect(loop.quit)
        job.finished.connect(loop.quit)
        deadline.start(90000)
        # A real Qt event loop releases the Python GIL while asset copies run.
        # This also accommodates installed Papirus assets on slower CI disks.
        if self.window.job is not None:
            loop.exec()
        deadline.stop()
        QApplication.processEvents()
        if self.window.job is not None:
            self.fail("GUI operation did not complete within 90 seconds")
    def test_preview_click_and_restore(self):
        self.assertFalse(self.window.pixmap.isNull())
        self.assertTrue(self.window.apply.isEnabled())
        self.assertFalse(self.window.restore.isEnabled())
        self.window.gallery.setCurrentIndex(self.window.gallery.findData("madrid-gran-via"))
        self.window.variant.setCurrentIndex(self.window.variant.findData("claro"))
        self.window.panel.setChecked(True)
        QTest.qWait(60)
        if os.environ.get("AYUSOS_SCREENSHOT"):
            self.assertTrue(self.window.grab().save(os.environ["AYUSOS_SCREENSHOT"]))
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            QTest.mouseClick(self.window.apply,Qt.LeftButton)
            self.wait_idle()
            self.assertEqual(Config((self.branding.config/"kdeglobals").read_bytes()).vals("General")["ColorScheme"],SCHEME)
            self.assertIn(b"madrid-gran-via", (self.branding.config/LAYOUT).read_bytes())
            self.assertIn("aplicado",self.window.status.text())
            self.assertTrue(self.window.restore.isEnabled())
            self.assertTrue(self.window.icons.isEnabled())
            journal=(self.branding.state/"active.json").read_bytes()
            QTest.mouseClick(self.window.icons,Qt.LeftButton)
            self.wait_idle()
            self.assertIn("actualizados",self.window.status.text())
            self.assertEqual((self.branding.state/"active.json").read_bytes(),journal)
            QTest.mouseClick(self.window.restore,Qt.LeftButton)
            self.wait_idle()
        self.assertEqual((self.branding.config/"kdeglobals").read_bytes(),KDE_BYTES)
        self.assertEqual((self.branding.config/LAYOUT).read_bytes(),LAYOUT_BYTES)
        self.assertEqual((self.branding.config/SHELL).read_bytes(),SHELL_BYTES)
        self.assertIn("recuperó",self.window.status.text())
        self.assertTrue(self.window.apply.isEnabled())
    def test_ghostty_button_after_active_theme(self):
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            QTest.mouseClick(self.window.apply,Qt.LeftButton)
            self.wait_idle()
            self.assertTrue(self.window.ghostty_apply.isEnabled())
            QTest.mouseClick(self.window.ghostty_apply,Qt.LeftButton)
            self.wait_idle()
            self.assertIn("aplicada",self.window.status.text())
            self.assertIn(b"config-file = themes/AyusOSBranding",(self.branding.config/"ghostty/config").read_bytes())
            QTest.mouseClick(self.window.restore,Qt.LeftButton)
            self.wait_idle()
        self.assertFalse((self.branding.config/"ghostty/config").exists())
        self.assertEqual((self.branding.config/"kdeglobals").read_bytes(),KDE_BYTES)

    def test_cancel_does_not_change_config(self):
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
            QTest.mouseClick(self.window.apply,Qt.LeftButton)
        self.assertIsNone(self.window.job)
        self.assertEqual((self.branding.config/"kdeglobals").read_bytes(),KDE_BYTES)

if __name__=="__main__":unittest.main()
