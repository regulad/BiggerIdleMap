"""Build the biggerIdleMap release.

  uv run build.py               # -> dist/biggerIdleMap-<version>.zip, containing pak01_dir.vpk

Deadlock's own files come from third_party/GameTracking-Deadlock, a git submodule of SteamTracking's
GameTracking-Deadlock, which commits the game's files, decompiled, after every Deadlock update. The
submodule's commit is the Deadlock build the mod is built for, and its steam.inf names it.

The mod's changes to the game's own files are git patches in patches/. Every build copies the files
they touch into build/game and applies the patches there. If Valve changes the lines a patch
touches, the build stops with git's error; "Changing the patch" in README.md says how to update it.

The enlarged size is checked against the vanilla minimap geometry in the game's hud.css.
Everything under src/ is compiled as is, and every compiled file is read back with Source2Viewer-CLI.
"""
import argparse
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import vpk

import panorama

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
PATCHES = ROOT / "patches"
BUILD = ROOT / "build"
GAME = BUILD / "game"
DIST = ROOT / "dist"
TOOLS = ROOT / ".tools"

CITADEL = ROOT / "third_party/GameTracking-Deadlock/game/citadel"
STEAM_INF = CITADEL / "steam.inf"
PAK01 = CITADEL / "pak01_dir"  # the files in the game's pak01_dir.vpk, decompiled
HUD_CSS = "panorama/styles/hud.css"
HUD_HEIGHT = 1080  # Panorama lays the HUD out on a canvas 1080 units tall at every resolution.

# The first line Source2Viewer-CLI writes on a decompiled file, e.g. GameTracking-Deadlock's
# "<!-- xml reconstructed by Source 2 Viewer - ... -->" or "/* Prettified by Source 2 Viewer - ... */".
VRF_BANNER = re.compile(r"\A[^\n]*Source 2 Viewer[^\n]*\n")

# Source2Viewer-CLI (ValveResourceFormat, MIT) reads every compiled file back. It is fetched on
# first use into .tools/, pinned by version and sha256.
VRF_VERSION = "20.1"
VRF_URL = (f"https://github.com/ValveResourceFormat/ValveResourceFormat/releases/download/"
           f"{VRF_VERSION}/cli-windows-x64.zip")
VRF_SHA256 = "67aaf8a67a85ca60fd09ff343e62103a4cdf3a2d177fc656231d7d734c5b3aa3"


def game_build() -> str:
    """The Deadlock build the submodule holds, e.g. "6891": ClientVersion in its steam.inf."""
    if not STEAM_INF.is_file():
        raise SystemExit("third_party/GameTracking-Deadlock is empty; run: git submodule update --init")
    m = re.search(r"^ClientVersion=(\d+)\s*$", STEAM_INF.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"{STEAM_INF.relative_to(ROOT).as_posix()} has no ClientVersion line")
    return m.group(1)


def release_version(requested: str | None) -> str:
    """A release's version: the Deadlock build it's built against, with _1, _2, ... for later
    releases on the same build (6891, 6891_1). A requested version must be for the submodule's build."""
    game = game_build()
    if requested is None:
        return game
    if not re.fullmatch(rf"{game}(_[1-9]\d*)?", requested):
        raise SystemExit(f"--version {requested} isn't for the Deadlock build in third_party/, {game} "
                         f"(expected {game} or {game}_<n>)")
    return requested


def ensure_vrf() -> Path:
    exe = TOOLS / f"vrf-{VRF_VERSION}" / "Source2Viewer-CLI.exe"
    if exe.exists():
        return exe
    if sys.platform != "win32":
        raise SystemExit("Only the Windows build of Source2Viewer-CLI is pinned; pass --vrf <path to Source2Viewer-CLI>.")
    print(f"fetching Source2Viewer-CLI {VRF_VERSION} ...")
    with urllib.request.urlopen(VRF_URL) as resp:
        data = resp.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != VRF_SHA256:
        raise SystemExit(f"Source2Viewer-CLI download hash mismatch: got {digest}, expected {VRF_SHA256}")
    exe.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as f:
        f.write(data)
        zipfile.ZipFile(f).extractall(exe.parent)
    return exe


def decompile(vrf: Path, out: Path, *args: str) -> str:
    """Run Source2Viewer-CLI with -o out -d and return the decompiled text."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    r = subprocess.run([str(vrf), *args, "-o", str(out), "-d"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out.is_file():
        raise SystemExit(f"Source2Viewer-CLI failed ({r.returncode}) on {' '.join(args)}:\n{r.stdout}\n{r.stderr}")
    return out.read_text(encoding="utf-8")


def git(cwd: Path, *args: str, failure: str | None = None) -> str:
    """Run git in cwd and return its output. On failure, stop with failure (or the command) and git's error."""
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"{failure or 'git ' + ' '.join(args) + ' failed'}:\n{r.stderr.strip()}")
    return r.stdout


def patched_sources() -> dict[str, str]:
    """The game files that patches/ changes, with the patches applied.

    They are laid out in GAME, a scratch git work tree whose index holds the vanilla files and whose
    working tree holds the patched ones, so `git -C build/game diff` is the patches' change."""
    if not shutil.which("git"):
        raise SystemExit("git not found; it applies the patches in patches/.")
    patches = sorted(PATCHES.glob("*.patch"))
    GAME.mkdir(parents=True)
    git(GAME, "init", "-q")
    paths = set()
    for patch in patches:
        # --numstat lists the files a patch touches without applying it: "added\tdeleted\tpath".
        for entry in git(GAME, "apply", "--numstat", "-z", str(patch)).split("\0"):
            if entry:
                paths.add(entry.split("\t", 2)[2])
    for rel in sorted(paths):
        if not (PAK01 / rel).is_file():
            raise SystemExit(f"patches/ changes {rel}, which isn't in third_party/GameTracking-Deadlock")
        text = (PAK01 / rel).read_text(encoding="utf-8")
        (GAME / rel).parent.mkdir(parents=True, exist_ok=True)
        (GAME / rel).write_text(VRF_BANNER.sub("", text), encoding="utf-8", newline="\n")
    git(GAME, "add", "-A")
    for patch in patches:
        git(GAME, "apply", str(patch), failure=f"{patch.name} doesn't apply to this Deadlock build; "
                                               f"see \"Changing the patch\" in README.md")
    return {rel: (GAME / rel).read_text(encoding="utf-8") for rel in sorted(paths)}


def css_length(hud_css: str, selector: str, prop: str, unit: str, default: float | None = None) -> float:
    """A length from a vanilla rule, e.g. ("#minimap_persp", "height", "px") -> 520."""
    block = re.search(rf"^{re.escape(selector)}\s*\{{([^}}]*)\}}", hud_css, re.M)
    value = block and re.search(rf"^\s*{re.escape(prop)}:\s*(-?[\d.]+){re.escape(unit)};", block.group(1), re.M)
    if value:
        return float(value.group(1))
    if default is not None:
        return default
    raise SystemExit(f"hud.css: no '{prop}: <n>{unit}' in the {selector} rule")


def enlarged_geometry(hud_css: str, scale: float) -> dict[str, str]:
    """ui-scale for the enlarged #minimap_persp, checked against the screen height. The widget
    (520 tall as of 2026-10, including room for the hints above the map) keeps its bottom margin,
    which is in its parent's units and so isn't scaled."""
    height = css_length(hud_css, "#minimap_persp", "height", "px")
    margin = css_length(hud_css, "#minimap_persp", "margin-bottom", "px", 0)
    most = (HUD_HEIGHT - margin) / height
    if scale > most:
        raise SystemExit(f"--scale {scale} makes the minimap taller than the screen; the most that fits is {most:.2f}")
    return {"PERSP_UI_SCALE": f"{scale * 100:.2f}%"}


def syntax_check(rel: str, text: str) -> None:
    """Fail the build on a JS syntax error, if node is available."""
    node = shutil.which("node")
    if not node:
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "check.js"
        path.write_text(text, encoding="utf-8")
        r = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"JS syntax error in {rel}:\n{r.stderr}")


def render(text: str, values: dict[str, str]) -> str:
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values[m.group(1)], text)


def remove_readonly(func, path, _exc) -> None:
    """shutil.rmtree onexc handler for git's read-only object files on Windows, from the example in
    Python's shutil documentation (https://docs.python.org/3/library/shutil.html#rmtree-example)."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def build(vrf: Path, scale: float, version: str) -> Path:
    if BUILD.exists():
        shutil.rmtree(BUILD, onexc=remove_readonly)
    stage = BUILD / "stage"
    stage.mkdir(parents=True)
    work = BUILD / "work"

    # Sources: the game's files as patches/ changes them, plus everything under src/.
    sources = patched_sources()
    values = enlarged_geometry((PAK01 / HUD_CSS).read_text(encoding="utf-8"), scale)
    for path in sorted(SRC.rglob("*")):
        if path.is_file():
            sources[path.relative_to(SRC).as_posix()] = render(path.read_text(encoding="utf-8"), values)

    for rel, text in sources.items():
        if rel.endswith(".vts"):
            syntax_check(rel, text)
        out_rel, data = panorama.compile_text(rel, text)
        dest = stage / out_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        print(f"  {rel} -> {out_rel} ({len(data)} bytes)")

        # Read it back with an independent parser before shipping it.
        back = decompile(vrf, work / "readback" / rel, "-i", str(dest))
        if back != text:
            raise SystemExit(f"read-back of {out_rel} differs from its source; the container format is off")

    out_vpk = BUILD / "pak01_dir.vpk"
    vpk.new(str(stage)).save(str(out_vpk))

    DIST.mkdir(exist_ok=True)
    release = DIST / f"biggerIdleMap-{version}.zip"
    with zipfile.ZipFile(release, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(out_vpk, out_vpk.name)
    print(f"packed -> {release} ({release.stat().st_size} bytes)")
    return release


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vrf", help="path to Source2Viewer-CLI (default: fetched into .tools/)")
    ap.add_argument("--scale", type=float, default=1.5,
                    help="minimap size while you're not fighting, relative to vanilla (default 1.5)")
    ap.add_argument("--version", help="release version: the Deadlock build, or <build>_<n> for a later "
                                      "release on the same build (default: the submodule's build)")
    args = ap.parse_args()
    if args.scale <= 0:
        ap.error("--scale must be positive")

    version = release_version(args.version)
    vrf = Path(args.vrf) if args.vrf else ensure_vrf()
    build(vrf, args.scale, version)


if __name__ == "__main__":
    main()
