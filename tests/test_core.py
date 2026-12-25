# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from ayusos_branding.core import (
    Branding, BrandingError, Conflict, Config, ASSETS, LAYOUT, SHELL,
    SCHEME, THEME, ICON, pack_record, unpack_record, restore_merge, atomic,
)

class Session:
    def __init__(self): self.running=True;self.stops=0;self.starts=0;self.fail_once=False;self.refreshes=0
    def compatible(self, restoring=False, theme=False): pass
    def active(self): return self.running
    def stop(self): self.running=False;self.stops+=1
    def start(self):
        self.starts+=1
        if self.fail_once:
            self.fail_once=False;raise OSError("reinicio simulado")
        self.running=True
    def refresh(self): self.refreshes += 1

LAYOUT_BYTES=b"""[Containments][1]
plugin=org.kde.plasma.folder
wallpaperplugin=org.kde.image
lastScreen=0

[Containments][1][Wallpaper][org.kde.image][General]
Image=file:///mi-fondo.jpg
FillMode=1

[Containments][7]
plugin=org.kde.panel
location=3
formfactor=3
lastScreen=1

[Containments][7][Applets][8]
plugin=org.kde.plasma.kickoff

[Containments][7][Applets][8][Configuration][General]
icon=distro-original

[Containments][7][Applets][9]
plugin=org.kde.plasma.icontasks

[Containments][7][Applets][9][Configuration][General]
launchers=applications:org.kde.dolphin.desktop

[Containments][7][General]
AppletOrder=8;9
"""
SHELL_BYTES=b"[PlasmaViews][Panel 7]\nfloating=0\n[PlasmaViews][Panel 7][Defaults]\nthickness=35\n"
KDE_BYTES=b"# Mi configuracion\n[General]\nColorScheme=BreezeLight\nfont=Personal\nColorSchemeHash=original\n[KDE]\nLookAndFeelPackage=org.original.desktop\n[Icons]\nTheme=Original\n[Unrelated]\nkeep=yes\n"

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.home=Path(self.temp.name)
        self.cfg=self.home/".config";self.cfg.mkdir()
        (self.cfg/LAYOUT).write_bytes(LAYOUT_BYTES)
        (self.cfg/SHELL).write_bytes(SHELL_BYTES)
        (self.cfg/"kdeglobals").write_bytes(KDE_BYTES)
        (self.cfg/"kdeglobals").chmod(0o640)
        self.session=Session()
        self.app=Branding(home=self.home,config=self.cfg,data=self.home/".local/share",state=self.home/".local/state",session=self.session)
    def tearDown(self): self.temp.cleanup()
    def raw(self,name): return (self.cfg/name).read_bytes()
    def apply(self,**opts): return self.app.apply(**opts)
    def assert_original(self):
        self.assertEqual(self.raw("kdeglobals"),KDE_BYTES)
        self.assertEqual(self.raw(LAYOUT),LAYOUT_BYTES)
        self.assertEqual(self.raw(SHELL),SHELL_BYTES)
        self.assertFalse((self.cfg/"kwinrc").exists())
        self.assertEqual((self.cfg/"kdeglobals").stat().st_mode & 0o777,0o640)
    def test_folder_aliases_and_dolphin_teal(self):
        papirus=self.home/"fixture-papirus"
        places=papirus/"48x48/places";places.mkdir(parents=True)
        apps=papirus/"48x48/apps";apps.mkdir(parents=True)
        teal=b'<svg fill="#16a085"/>'
        for name in ("folder-teal","folder-teal-open","folder-teal-documents"):
            (places/(name+".svg")).write_bytes(teal)
        original=b'<svg fill="#5294e2" stroke="#4877b1"><path fill="#1d344f"/></svg>'
        for name in ("user-home","folder-visiting"):
            (places/(name+".svg")).write_bytes(original)
        (apps/"org.kde.dolphin.svg").write_bytes(b'<svg fill="#127bdc" stroke="#1F6394"><path fill="#ffffff"/></svg>')
        self.app.install_icon_assets(papirus)
        target=self.app.data/"icons"/ICON
        for name in ("folder","inode-directory","folder-open","folder-documents"):
            self.assertEqual((target/"48x48/places"/(name+".svg")).read_bytes(),teal)
        for name in ("user-home","folder-visiting"):
            value=(target/"48x48/places"/(name+".svg")).read_bytes()
            self.assertEqual(value,b'<svg fill="#16a085" stroke="#12806a"><path fill="#0c4237"/></svg>')
        for name in ("dolphin","org.kde.dolphin"):
            self.assertEqual((target/"48x48/apps"/(name+".svg")).read_bytes(),b'<svg fill="#16a085" stroke="#12806a"><path fill="#ffffff"/></svg>')
        index=(target/"index.theme").read_text()
        self.assertIn("[48x48/apps]\nSize=48\nContext=Applications",index)
        self.assertIn("[48x48/places]\nSize=48\nContext=Places",index)

    def test_refresh_icons_preserves_original_journal(self):
        self.assertFalse(self.app.can_update_icons())
        self.apply(panel=True)
        self.assertTrue(self.app.can_update_icons())
        journal=(self.app.state/"active.json").read_bytes()
        files={p:p.read_bytes() for p in self.cfg.iterdir() if p.is_file()}
        stops=self.session.stops
        self.assertIn("actualizados",self.app.update_icons())
        self.assertEqual((self.app.state/"active.json").read_bytes(),journal)
        self.assertEqual({p:p.read_bytes() for p in self.cfg.iterdir() if p.is_file()},files)
        self.assertEqual(self.session.stops,stops)
        self.app.restore()
        self.assert_original()
        with self.assertRaises(BrandingError):self.app.update_icons()

    def test_refresh_icons_does_not_override_changed_theme(self):
        self.apply()
        p=self.cfg/"kdeglobals"
        p.write_bytes(p.read_bytes().replace(b"Theme=AyusOSBranding",b"Theme=Personal"))
        self.assertFalse(self.app.can_update_icons())
        with self.assertRaises(BrandingError):self.app.update_icons()

    def test_icon_refresh_preflight_preserves_personal_asset(self):
        papirus=self.home/"fixture-papirus"
        rel=papirus/"48x48/places";rel.mkdir(parents=True)
        source=rel/"folder-teal.svg";source.write_bytes(b'<svg fill="#16a085"/>')
        self.app.install_icon_assets(papirus)
        dest=self.app.data/"icons"/ICON/"48x48/places"
        personal=dest/"inode-directory.svg";personal.write_bytes(b'<svg>personal</svg>')
        before=(dest/"folder.svg").read_bytes()
        source.write_bytes(b'<svg fill="#12806a"/>')
        with self.assertRaises(BrandingError):self.app.install_icon_assets(papirus)
        self.assertEqual((dest/"folder.svg").read_bytes(),before)
        self.assertEqual(personal.read_bytes(),b'<svg>personal</svg>')

    def test_apply_and_exact_byte_restore(self):
        self.apply(panel=True)
        self.assertEqual(Config(self.raw("kdeglobals")).vals("General")["ColorScheme"],SCHEME)
        self.assertEqual(Config(self.raw("kdeglobals")).vals("KDE")["LookAndFeelPackage"],"org.original.desktop")
        self.assertEqual(Config(self.raw("kdeglobals")).vals("General")["AccentColor"],"0,0,0,0")
        installed=(self.app.data/"color-schemes"/(SCHEME+".colors")).read_bytes()
        self.assertEqual(Config(self.raw("kdeglobals")).vals("General")["ColorSchemeHash"],hashlib.sha1(installed).hexdigest())
        self.assertEqual(Config(self.raw("kdeglobals")).vals("WM")["activeBackground"],"39,44,49")
        self.assertEqual(Config(self.raw("kdeglobals")).vals("Icons")["Theme"],ICON)
        self.assertEqual(Config(self.raw("kdeglobals")).vals("Unrelated")["keep"],"yes")
        layout=Config(self.raw(LAYOUT))
        self.assertIn("org.ayusos.branding.cumbre-de-jade",layout.vals("Containments][1][Wallpaper][org.kde.image][General")["Image"])
        self.assertEqual(layout.vals("Containments][7")["lastScreen"],"1")
        self.assertEqual(layout.vals("Containments][7][Applets][9][Configuration][General")["launchers"],"applications:org.kde.dolphin.desktop")
        self.assertEqual(layout.vals("Containments][7")["location"],"4")
        self.assertEqual(Config(self.raw(SHELL)).vals("PlasmaViews][Panel 7][Defaults")["thickness"],"44")
        self.assertIsNotNone(self.app.journal())
        self.app.restore()
        self.assert_original()
        self.assertIsNone(self.app.journal())
    def test_wallpaper_only_no_theme_or_panel(self):
        self.apply(theme=False,wallpaper=True,slug="templario",variant="claro")
        self.assertEqual(self.raw("kdeglobals"),KDE_BYTES)
        self.assertEqual(self.raw(SHELL),SHELL_BYTES)
        self.assertIn(b"images/2560x1440.jpg",self.raw(LAYOUT))
        self.app.restore()
        self.assert_original()
    def test_theme_only_preserves_layout(self):
        self.apply(theme=True,wallpaper=False)
        self.assertEqual(self.raw(LAYOUT),LAYOUT_BYTES)
        self.assertEqual(self.raw(SHELL),SHELL_BYTES)
        self.app.restore()
        self.assert_original()
    def test_panel_only_preserves_widget_list(self):
        self.apply(theme=False,wallpaper=False,panel=True)
        self.assertEqual(Config(self.raw(LAYOUT)).vals("Containments][7][General")["AppletOrder"],"8;9")
        self.assertEqual(Config(self.raw(LAYOUT)).vals("Containments][7][Applets][8][Configuration][General")["icon"],"distro-original")
        self.app.restore();self.assert_original()
    def test_ghostty_keeps_existing_personal_config(self):
        p=self.cfg/"ghostty";p.mkdir()
        original=b"theme = personal\nfont-size = 13\n# conservar\n"
        (p/"config").write_bytes(original)
        result=self.apply(theme=False,wallpaper=False,ghostty=True)
        self.assertTrue((p/"config").read_bytes().startswith(original))
        self.assertIn(b"config-file = themes/AyusOSBranding", (p/"config").read_bytes())
        self.assertTrue((p/"themes/AyusOSBranding").is_file())
        self.assertIn("aplicada",result)
        self.assertEqual(self.session.stops,0)
        self.app.restore()
        self.assertEqual((p/"config").read_bytes(),original)
        self.assertEqual(self.session.stops,0)

    def test_ghostty_uses_existing_latest_file_and_keeps_later_edits(self):
        p=self.cfg/"ghostty";p.mkdir()
        modern=b"font-size = 12\n"
        legacy=b"font-size = 15\r\nbackground = ffffff"
        (p/"config.ghostty").write_bytes(modern)
        (p/"config").write_bytes(legacy)
        self.app.apply_ghostty()
        self.assertEqual((p/"config.ghostty").read_bytes(),modern)
        current=(p/"config").read_bytes()
        self.assertTrue(current.startswith(legacy+b"\r\n"))
        self.assertIn(b"config-file = themes/AyusOSBranding\r\n",current)
        (p/"config").write_bytes(current+b"window-padding-x = 9\r\n")
        self.app.restore()
        self.assertEqual((p/"config.ghostty").read_bytes(),modern)
        self.assertIn(b"window-padding-x = 9", (p/"config").read_bytes())
        self.assertNotIn(b"BEGIN AyusOS Branding", (p/"config").read_bytes())

    def test_ghostty_new_file_removed_on_restore(self):
        self.app.apply_ghostty()
        target=self.cfg/"ghostty/config"
        self.assertTrue(target.is_file())
        self.app.restore()
        self.assertFalse(target.exists())

    def test_ghostty_modern_only_file(self):
        p=self.cfg/"ghostty";p.mkdir()
        original=b"font-size = 13\n"
        (p/"config.ghostty").write_bytes(original)
        self.app.apply_ghostty()
        self.assertFalse((p/"config").exists())
        self.assertIn(b"config-file", (p/"config.ghostty").read_bytes())
        self.app.restore()
        self.assertEqual((p/"config.ghostty").read_bytes(),original)

    def test_combined_ghostty_and_plasma_restoration(self):
        p=self.cfg/"ghostty";p.mkdir()
        (p/"config").write_text("background = ffffff\n")
        self.apply(panel=True,ghostty=True)
        self.assertIn("ghostty/config",self.app.journal()[0])
        self.assertIn(b"AyusOSBranding", (p/"config").read_bytes())
        self.app.restore()
        self.assert_original()
        self.assertEqual((p/"config").read_text(),"background = ffffff\n")

    def test_add_ghostty_to_active_branding_preserves_original_journal(self):
        self.apply(panel=True)
        before,after,status=self.app.journal()
        stops=self.session.stops
        self.app.apply_ghostty()
        saved=self.app.journal()
        self.assertEqual({k:saved[0][k] for k in before},before)
        self.assertEqual({k:saved[1][k] for k in after},after)
        self.assertEqual(self.session.stops,stops)
        self.app.apply_ghostty()
        self.assertEqual(self.app.journal(),saved)
        self.app.restore()
        self.assert_original()
        self.assertFalse((self.cfg/"ghostty/config").exists())

    def test_ghostty_modified_managed_block_is_conflict(self):
        self.app.apply_ghostty()
        p=self.cfg/"ghostty/config"
        altered=p.read_bytes().replace(b"themes/AyusOSBranding",b"themes/Personal")
        p.write_bytes(altered)
        with self.assertRaises(Conflict):self.app.restore()
        self.assertEqual(p.read_bytes(),altered)
        self.assertIsNotNone(self.app.journal())

    def test_ghostty_symlink_directory_rejected(self):
        elsewhere=self.home/"elsewhere";elsewhere.mkdir()
        (elsewhere/"config").write_text("font-size = 16\n")
        (self.cfg/"ghostty").symlink_to(elsewhere,target_is_directory=True)
        with self.assertRaises(BrandingError):self.app.apply_ghostty()
        self.assertEqual((elsewhere/"config").read_text(),"font-size = 16\n")
        self.assertIsNone(self.app.journal())

    def test_state_conflict_preserves_later_setting(self):
        self.apply()
        p=self.cfg/"kdeglobals"
        p.write_bytes(p.read_bytes().replace(b"ColorScheme=AyusOSBranding",b"ColorScheme=MyNewTheme"))
        altered=p.read_bytes()
        with self.assertRaises(Conflict): self.app.restore()
        self.assertEqual(p.read_bytes(),altered)
        self.assertIsNotNone(self.app.journal())
        self.assertTrue(self.session.active())
        self.app.restore(exact=True)
        self.assert_original()
        self.assertTrue(list(self.app.state.glob("restore-*.json")))
    def test_merge_retains_unrelated_changes_same_group(self):
        self.apply()
        p=self.cfg/"kdeglobals"
        p.write_bytes(p.read_bytes().replace(b"[General]\n",b"[General]\nNewKey=preserve\n"))
        self.app.restore()
        c=Config(p.read_bytes())
        self.assertEqual(c.vals("General")["NewKey"],"preserve")
        self.assertEqual(c.vals("General")["ColorScheme"],"BreezeLight")
    def test_apply_twice_preserves_original_snapshot(self):
        self.apply()
        before=(self.app.state/"active.json").read_bytes()
        with self.assertRaises(BrandingError): self.apply(slug="templario")
        self.assertEqual((self.app.state/"active.json").read_bytes(),before)
    def test_no_service_no_writes(self):
        self.session.running=False
        with self.assertRaises(BrandingError): self.apply()
        self.assert_original()
    def test_failure_after_writes_recovers(self):
        self.session.fail_once=True
        with self.assertRaises(OSError): self.apply(panel=True)
        self.assert_original()
        self.assertTrue(self.session.active())
        self.assertIsNone(self.app.journal())
    def test_symlink_config_rejected(self):
        target=self.home/"target";target.write_text("unchanged")
        (self.cfg/"kwinrc").symlink_to(target)
        with self.assertRaises(OSError): self.apply()
        self.assertEqual(target.read_text(),"unchanged")
        self.assertEqual(self.session.stops,0)
    def test_hardlink_rejected(self):
        target=self.home/"target";target.write_text("unchanged")
        os.link(target,self.cfg/"kwinrc")
        with self.assertRaises(BrandingError): self.apply()
        self.assertEqual(target.read_text(),"unchanged")
        self.assertEqual(self.session.stops,0)
    def test_symlink_asset_dir_rejected(self):
        elsewhere=self.home/"elsewhere";elsewhere.mkdir()
        self.app.data.mkdir(parents=True)
        (self.app.data/"icons").symlink_to(elsewhere,target_is_directory=True)
        with self.assertRaises(BrandingError): self.apply()
        self.assertFalse(list(elsewhere.iterdir()))
        self.assert_original()
    def test_resource_collision_refuses(self):
        target=self.app.data/"color-schemes/AyusOSBranding.colors"
        target.parent.mkdir(parents=True);target.write_text("personal")
        with self.assertRaises(BrandingError): self.apply()
        self.assertEqual(target.read_text(),"personal")
        self.assert_original()
    def test_blocked_duplicate_or_immutable(self):
        for bad in (b"[General]\nColorScheme=x\nColorScheme=y\n",
                    b"[General]\nColorScheme[$i]=x\n",
                    b"[General][$i]\nColorScheme=x\n"):
            (self.cfg/"kdeglobals").write_bytes(bad)
            with self.assertRaises(BrandingError): self.apply()
            self.assertEqual((self.cfg/"kdeglobals").read_bytes(),bad)
        self.assertEqual(self.session.stops,0)
    def test_invalid_slug(self):
        with self.assertRaises(BrandingError): self.apply(slug="../../outside")
        self.assert_original()
    def test_missing_desktop_refuses(self):
        (self.cfg/LAYOUT).write_bytes(b"[Containments][1]\nplugin=unknown\n")
        with self.assertRaises(BrandingError): self.apply()
        self.assertEqual(self.session.stops,0)
    def test_pending_journal_recovery(self):
        self.apply()
        a,b,status=self.app.journal()
        atomic(self.app.state/"active.json",pack_record(a,b,"prepared"))
        self.session.running=False
        self.app.restore()
        self.assert_original()
        self.assertTrue(self.session.active())
    def test_record_corrupt_and_wrong_filename(self):
        with self.assertRaises(BrandingError): unpack_record(b'{}')
        with self.assertRaises(BrandingError): unpack_record(pack_record({"../../out":b"no"},{"../../out":b"yes"}))
    def test_lock_excludes_other_operation(self):
        with self.app.lock():
            with self.assertRaises(BrandingError): self.apply()
        self.assert_original()
    def test_multi_panel_and_screen_preservation(self):
        layout=LAYOUT_BYTES+b"""
[Containments][12]
plugin=org.kde.panel
location=4
formfactor=2
lastScreen=1
[Containments][15]
plugin=org.kde.panel
location=3
formfactor=3
lastScreen=2
"""
        (self.cfg/LAYOUT).write_bytes(layout)
        self.apply(theme=False,wallpaper=False,panel=True)
        changed=Config(self.raw(LAYOUT))
        self.assertEqual(changed.vals("Containments][7")["location"],"3")
        self.assertEqual(changed.vals("Containments][12")["location"],"4")
        self.assertEqual(changed.vals("Containments][15")["location"],"4")
        self.assertEqual(changed.vals("Containments][15")["lastScreen"],"2")
        self.assertEqual(changed.vals("Containments][7][General")["AppletOrder"],"8;9")
        shell=Config(self.raw(SHELL))
        self.assertEqual(shell.vals("PlasmaViews][Panel 7][Defaults")["thickness"],"35")
        self.assertEqual(shell.vals("PlasmaViews][Panel 12][Defaults")["thickness"],"44")
        self.assertEqual(shell.vals("PlasmaViews][Panel 15][Defaults")["thickness"],"44")
        self.app.restore()
        self.assertEqual(self.raw(LAYOUT),layout)
        self.assertEqual(self.raw(SHELL),SHELL_BYTES)
    def test_unidentified_panel_screen_refuses(self):
        (self.cfg/LAYOUT).write_bytes(LAYOUT_BYTES.replace(b"lastScreen=1",b"lastScreen=-1"))
        with self.assertRaises(BrandingError): self.apply(theme=False,wallpaper=False,panel=True)
        self.assertEqual(self.session.stops,0)
    def test_asset_upgrade_preserves_user_modification(self):
        target=self.app.data/"icons/AyusOSBranding/a.svg"
        self.app.install(target,b"version1")
        self.app.install(target,b"version2")
        self.assertEqual(target.read_bytes(),b"version2")
        target.write_bytes(b"personal")
        with self.assertRaises(BrandingError): self.app.install(target,b"version3")
        self.assertEqual(target.read_bytes(),b"personal")
    def test_corrupted_asset_ledger_refuses_overwrite(self):
        target=self.app.data/"icons/AyusOSBranding/a.svg"
        self.app.install(target,b"old")
        (self.app.state/"assets.json").write_text("not json")
        with self.assertRaises(BrandingError): self.app.install(target,b"new")
        self.assertEqual(target.read_bytes(),b"old")
    def test_restore_keeps_written_original_when_restart_fails(self):
        self.apply(panel=True)
        self.session.fail_once=True
        with self.assertRaisesRegex(BrandingError,"apariencia anterior está escrita"):
            self.app.restore()
        self.assert_original()
        self.assertIsNotNone(self.app.journal())
        self.assertFalse(self.session.active())
        self.app.restore()
        self.assert_original()
        self.assertTrue(self.session.active())
        self.assertIsNone(self.app.journal())

    def test_real_session_start_limit_retry_only(self):
        import subprocess
        from types import SimpleNamespace
        from unittest.mock import patch
        from ayusos_branding.core import Session as RealSession, UNIT
        command=("/usr/bin/systemctl","--user","start",UNIT)
        session=RealSession()
        with patch.object(session,"active",return_value=True), patch.object(session,"run",side_effect=[
            subprocess.CalledProcessError(1,command,stderr="limit"),
            SimpleNamespace(stdout="start-limit-hit\n"),
            SimpleNamespace(stdout=""),
            SimpleNamespace(stdout=""),
        ]) as run:
            session.start()
            self.assertEqual(run.call_args_list[2].args,("/usr/bin/systemctl","--user","reset-failed",UNIT))
            self.assertEqual(run.call_count,4)
        with patch.object(session,"run",side_effect=[
            subprocess.CalledProcessError(1,command,stderr="other issue"),
            SimpleNamespace(stdout="exit-code\n"),
        ]) as run:
            with self.assertRaises(subprocess.CalledProcessError):session.start()
            self.assertEqual(run.call_count,2)

    def test_assets_manifest(self):
        manifest=json.loads((ASSETS/"manifest.json").read_text())
        self.assertEqual(sum(name.startswith("wallpapers/") for name in manifest),24)
        for name,value in manifest.items():
            self.assertEqual(hashlib.sha256(self.app.asset(name)).hexdigest(),value)

if __name__=="__main__": unittest.main()
