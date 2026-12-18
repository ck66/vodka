#!/usr/bin/env python3
"""Replace the ray-query HLSL replacements in a portable package with their
tier-1.0 stub builds and ship `ambient-live.txt` beside the executable.

Run after `scripts/build-release.ps1 -SkipInstaller`. Every `*.compute.hlsl`
under `shaders/replace/` that uses HLSL `RayQuery` and is not one of the seven
programs the translator substitutes (`sites::TABLE`) is rebuilt with
`.github/rt-stub/rayquery_stub.hlsli` prepended: same source, but every query
is a miss and no inline ray-tracing intrinsic is emitted, so the pipeline is
accepted by a device below ray-tracing tier 1.1 (its `PSV0` no longer binds a
structure view, so the matching `.views` sidecar is removed from the package).
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The programs whose queries the translator itself substitutes (sites::TABLE).
SITES = {
    "f607780aa8e502d0",
    "0873f80dd84a3c5c",
    "32ed072b9f845048",
    "36f04a4ed0ad1d9b",
    "3592426e3e9142d8",
    "b58eb3ca6ee46427",
    "f22a76fcb967ee59",
}


def dxc() -> str:
    named = os.environ.get("DXC")
    if named and os.path.isfile(named):
        return named
    kits = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:/Program Files (x86)"), "Windows Kits", "10", "bin")
    found = []
    if os.path.isdir(kits):
        for ver in os.listdir(kits):
            exe = os.path.join(kits, ver, "x64", "dxc.exe")
            if os.path.isfile(exe):
                found.append(exe)
    if found:
        return sorted(found)[-1]
    return "dxc"


def uses_rayquery(text: str, folder: str, seen=None) -> bool:
    if "RayQuery" in text:
        return True
    seen = set() if seen is None else seen
    import re
    for inc in re.findall(r'^\s*#\s*include\s+"([^"]+)"', text, re.M):
        path = os.path.join(folder, os.path.basename(inc))
        if path in seen or not os.path.isfile(path):
            continue
        seen.add(path)
        with open(path, encoding="utf-8", errors="replace") as f:
            if uses_rayquery(f.read(), folder, seen):
                return True
    return False


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: apply_rt_stub_package.py <vodka-win64.zip>", file=sys.stderr)
        return 2
    zip_path = os.path.abspath(sys.argv[1])
    replace_dir = os.path.join(ROOT, "shaders", "replace")
    include_dir = os.path.join(ROOT, ".github", "rt-stub")
    compiler = dxc()
    selected = []
    for name in sorted(os.listdir(replace_dir)):
        if not name.endswith(".compute.hlsl"):
            continue
        h = name.split(".")[0]
        if h in SITES:
            continue
        path = os.path.join(replace_dir, name)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        if uses_rayquery(text, replace_dir):
            selected.append((h, name, text))
    if len(selected) < 50:
        print(f"expected the ray-query replacements, found {len(selected)}", file=sys.stderr)
        return 1
    print(f"compiling {len(selected)} stub replacements with {compiler}")
    stubs = {}
    with tempfile.TemporaryDirectory() as td:
        for h, name, text in selected:
            src = os.path.join(td, name)
            with open(src, "w", encoding="utf-8", newline="\n") as f:
                f.write('#include "rayquery_stub.hlsli"\n' + text)
            out = os.path.join(td, h + ".compute.dxil")
            cmd = [
                compiler, "-nologo", "-T", "cs_6_6", "-E", "main", "-HV", "2021", "-O3", "-Qstrip_reflect",
                "-I", include_dir, "-I", replace_dir, src, "-Fo", out,
            ]
            run = subprocess.run(cmd, capture_output=True, text=True)
            if run.returncode != 0:
                print(run.stdout, run.stderr, file=sys.stderr)
                print(f"DXC failed for {name}", file=sys.stderr)
                return 1
            with open(out, "rb") as f:
                stubs[h] = f.read()
    with zipfile.ZipFile(zip_path) as z:
        entries = [(info, z.read(info.filename)) for info in z.infolist()]
    ambient_path = os.path.join(ROOT, "ambient-live.txt")
    with open(ambient_path, "rb") as f:
        ambient = f.read()
    replaced = added_ambient = 0
    tmp_zip = zip_path + ".tmp"
    try:
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for info, data in entries:
                name = info.filename
                base = os.path.basename(name)
                if name.startswith("shader-replace/") and base.endswith(".compute.views"):
                    if base.split(".")[0] in stubs:
                        continue
                if name.startswith("shader-replace/") and base.endswith(".compute.dxil"):
                    h = base.split(".")[0]
                    if h in stubs:
                        data = stubs[h]
                        replaced += 1
                if name == "ambient-live.txt":
                    data = ambient
                    added_ambient += 1
                z.writestr(info, data)
            if not added_ambient:
                z.writestr("ambient-live.txt", ambient)
                added_ambient = 1
        if replaced != len(stubs):
            print(f"only replaced {replaced} of {len(stubs)} stub DXIL entries", file=sys.stderr)
            return 1
        os.replace(tmp_zip, zip_path)
    finally:
        if os.path.exists(tmp_zip):
            os.remove(tmp_zip)
    digest = hashlib.sha256()
    with open(zip_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    sums_path = os.path.join(os.path.dirname(zip_path), "SHA256SUMS.txt")
    lines = []
    if os.path.isfile(sums_path):
        with open(sums_path, encoding="ascii", errors="replace") as f:
            lines = [line for line in f.read().splitlines() if not line.rstrip().endswith("  " + os.path.basename(zip_path))]
    lines.append(f"{digest.hexdigest()}  {os.path.basename(zip_path)}")
    with open(sums_path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"replaced {replaced} DXILs, dropped views, ambient-live.txt x{added_ambient}; zip sha256 {digest.hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
