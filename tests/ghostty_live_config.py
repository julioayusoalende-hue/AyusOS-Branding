#!/usr/bin/env python3
"""Exercise real Ghostty parser in an isolated configuration, not user terminal."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ayusos_branding.core import Branding


class LabSession:
    def compatible(self, **kwargs): pass
    def reload_ghostty(self): return False


def effective(env):
    raw=subprocess.check_output(["ghostty","+show-config"],env=env,text=True,timeout=30)
    values={}
    for line in raw.splitlines():
        if line.strip().startswith("#") or "=" not in line:continue
        k,v=line.split("=",1)
        values[k.strip()]=v.strip()
    return values


def color(values,key):
    return values.get(key,"").casefold().lstrip("#")


with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    config=home/".config";ghost=config/"ghostty";ghost.mkdir(parents=True)
    env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(config),
         "XDG_DATA_HOME":str(home/".local/share"),"XDG_STATE_HOME":str(home/".local/state"),
         "GHOSTTY_PAGER":""}
    modern=b"font-size = 14\nbackground = ffffff\n"
    legacy=b"font-size = 16\nbackground = abcdef\nconfig-file = personal-colors\n"
    (ghost/"config.ghostty").write_bytes(modern)
    (ghost/"config").write_bytes(legacy)
    (ghost/"personal-colors").write_text("background = 123456\nforeground = ffffff\n")
    before=effective(env)
    assert color(before,"background")=="123456",before.get("background")
    # The actual Ghostty version determines precedence when both names exist.
    # Preserve the measured user setting, not an assumption about precedence.
    original_font=float(before["font-size"])
    assert original_font in (14,16),before.get("font-size")
    app=Branding(home=home, config=config, data=home/".local/share",state=home/".local/state",session=LabSession())
    app.apply_ghostty()
    after=effective(env)
    assert color(after,"background")=="071813",after.get("background")
    assert color(after,"foreground")=="e0f6ec",after.get("foreground")
    assert float(after["font-size"])==original_font,after.get("font-size")
    assert (ghost/"config.ghostty").read_bytes()==modern
    print("GHOSTTY_REAL_EFFECTIVE_PALETTE_PASS")
    app.restore()
    assert (ghost/"config").read_bytes()==legacy
    assert (ghost/"config.ghostty").read_bytes()==modern
    restored=effective(env)
    assert color(restored,"background")=="123456",restored.get("background")
    assert float(restored["font-size"])==original_font,restored.get("font-size")
    print("GHOSTTY_REAL_RESTORE_PASS")
