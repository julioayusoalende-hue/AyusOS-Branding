#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Materialize missing artwork from the pinned AyusOS repository and verify hashes."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/"ayusos_branding/assets"
manifest=json.loads((ASSETS/"manifest.json").read_text())
sources=json.loads((ROOT/"tools/resources.json").read_text())
assert sources.keys()==manifest.keys()

def verify(name,value):
    src=sources[name]
    if (len(value)!=src["bytes"] or hashlib.sha256(value).hexdigest()!=manifest[name]
        or hashlib.sha1(b"blob "+str(len(value)).encode()+b"\0"+value).hexdigest()!=src["git_blob"]):
        raise ValueError("Recurso no coincide: "+name)

def fetch(name):
    target=ASSETS/name
    if ASSETS not in target.resolve().parents:
        raise ValueError("Ruta no válida.")
    if target.exists():
        verify(name,target.read_bytes());return
    src=sources[name]
    request=urllib.request.Request(src["url"],headers={"User-Agent":"AyusOS Branding build"})
    with urllib.request.urlopen(request,timeout=60) as response:
        value=response.read(src["bytes"]+1)
    verify(name,value)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as out:
        temp=Path(out.name)
        try:
            out.write(value);out.flush()
            if target.exists():verify(name,target.read_bytes())
            else: temp.replace(target)
        finally:temp.unlink(missing_ok=True)

with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    list(pool.map(fetch,sources))
print(f"{len(sources)} recursos originales verificados.")
