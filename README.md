# BiggerIdleMap

[![](https://gamebanana.com/mods/embeddables/731543?type=large)](https://gamebanana.com/mods/731543)

Shows the minimap at 1.5× its normal size while you're not fighting. It returns to normal size while
any of these is true:

- you're in combat (the game's own in-combat state)
- you're holding Tab (scoreboard)
- you're zoomed in (ADS)

The whole minimap widget scales: map, icons, frame and district name. It stays in the bottom-right
corner.

| Not fighting | In combat |
| --- | --- |
| ![Enlarged minimap while not fighting](screenshot-idle.jpg) | ![Normal minimap in combat](screenshot-combat.jpg) |

## Install

With [Grimoire](https://grimoiremods.com/) or Deadlock Mod Manager, or by hand from a zip on the
[releases page](https://github.com/regulad/BiggerIdleMap/releases):

1. Copy `pak01_dir.vpk` into `Deadlock\game\citadel\addons\`. If that name is taken, rename it to
   the next free number (`pak02_dir.vpk`, ...).
2. Make sure `gameinfo.gi` mounts `citadel/addons`. Mod managers do this.
3. Restart Deadlock.

## Compatibility

- Only changes UI files: one layout, one stylesheet, one script.
- Replaces `panorama/layout/hud.xml`, so it conflicts with other mods that replace that file.
- A release's version is the Deadlock build it was built against, with `_1`, `_2`, ... for later
  releases on the same build (`6891`, `6891_1`). A game update that changes the HUD can turn the mod
  off until it's rebuilt.

In-combat state is set when you hit an enemy hero, or when a hero, neutral or trooper hits you.
Damage you deal to troopers or neutrals doesn't count.

## How it works

The three conditions are classes the game's C++ HUD already sets:

| Condition | Class | Panel |
| --- | --- | --- |
| In combat | `gInCombat` (global) | mirrored onto `#minimap_persp`, see below |
| Scoreboard (Tab) | `gScoreboardOpen` (global) | mirrored onto `#minimap_persp`, see below |
| Zoomed | `isZoomed` | `#health_and_abilities_container` |

A `<GlobalClassListener classes="..."/>` mirrors global classes onto its parent panel. Vanilla relies
on this: `hud_movement_speed.xml` has a childless `<GlobalClassListener classes="gShopOpen" />`, and
`hud_movement_speed.css` styles `CitadelHudMovementSpeed.gShopOpen`. So the mod adds one inside the
minimap's wrapper in `panorama/layout/hud.xml`. That, and including the mod's stylesheet and
script, is all of [`patches/hud.xml.patch`](patches/hud.xml.patch).

Zooming isn't a global class, and Panorama CSS can't select on unrelated panels, so
`panorama/scripts/bigger_idle_map.vts` (also included from `hud.xml`) polls all three 20 times a
second. When none is set, it puts `biggerIdleMapEnlarged` on `#minimap_persp`.

`panorama/styles/bigger_idle_map.css` only styles `#minimap_persp.biggerIdleMapEnlarged`, scaling the
whole minimap widget with `ui-scale`. Without the class, vanilla styling applies, which is also what
happens if the script fails.

## Build

Requirements: Windows, [uv](https://docs.astral.sh/uv/) and git. Deadlock itself isn't needed.

```powershell
git clone --recurse-submodules https://github.com/regulad/BiggerIdleMap.git
uv run build.py               # -> dist/biggerIdleMap-<version>.zip, containing pak01_dir.vpk
```

Options: `--scale 1.5` sets the enlarged size relative to vanilla (at most about 2.05), and
`--version 6891_1` names a later release on the same Deadlock build (the default is the build alone).

The build:

1. Takes Deadlock's files from `third_party/GameTracking-Deadlock`, a submodule of
   [SteamTracking/GameTracking-Deadlock](https://github.com/SteamTracking/GameTracking-Deadlock),
   which commits the game's files, decompiled, after every Deadlock update. The submodule's commit is
   the Deadlock build the mod is built for, and its `game/citadel/steam.inf` names it.
2. Copies the files that `patches/` changes into `build/game`, applies `patches/*.patch` there with
   `git apply`, and checks `--scale` against the vanilla minimap size in `hud.css`. If a game update
   breaks either, the build stops and says which.
3. Compiles the patched files and `src/` into Source 2 resources (`panorama.py`) and syntax-checks
   the script with `node --check` if Node is installed. No CSDK or `resourcecompiler.exe` is needed.
4. Reads every compiled file back with Source2Viewer-CLI, fetched into `.tools/` on first run and
   pinned by version and SHA-256, and checks it matches its source.
5. Packs `pak01_dir.vpk` and zips it.

### Updating to a new Deadlock build

Move the submodule to GameTracking-Deadlock's latest commit (each commit's title starts with the
build it tracks), build, and commit the submodule:

```powershell
git submodule update --remote third_party/GameTracking-Deadlock
uv run build.py
git commit -m "build(deadlock): build for Deadlock <build>" third_party/GameTracking-Deadlock
```

### Releasing

Push an annotated tag, `v` and the version, whose message is the release notes.
[`.github/workflows/build.yml`](.github/workflows/build.yml) builds it and publishes the zip as a
GitHub release. The tag has to be for the submodule's build.

```powershell
git tag -a v6891 -m "<notes>"
git push origin v6891
```

### Changing the patch

`build/game` is a scratch git work tree: its index holds the game's vanilla files and its working
tree the patched ones, so after a build `git -C build/game diff` shows what the mod changes. To
change the patch, edit the files there and save the diff before the next build, which resets
`build/game`:

```powershell
git -C build/game diff --output=../../patches/hud.xml.patch
uv run build.py
```

When a game update breaks the patch, the build leaves `build/game` vanilla. Apply the hunks that
still fit, redo the rejected ones by hand from the `.rej` files, delete those, and save the diff as
above:

```powershell
git -C build/game apply --reject ../../patches/hud.xml.patch
```

## LLM usage

<!--AI_USAGE_DISCLOSED-->
Anthropic's Claude Code using the model Claude Opus 5.5 was used to accelerate the iteration of this project.

## License

Written with Claude Opus 5.5 (Anthropic).

Available under the [AGPLv3](LICENSE) (or later). `panorama.py` also carries its upstream MIT notice.

## Credits

- [Vergir/deadlock-hud-resize](https://github.com/Vergir/deadlock-hud-resize) (MIT): the Panorama
  resource compiler code, adapted.
- [ValveResourceFormat/ValveResourceFormat](https://github.com/ValveResourceFormat/ValveResourceFormat)
  (MIT): Source2Viewer-CLI, used to read the compiled files back.
- [SteamTracking/GameTracking-Deadlock](https://github.com/SteamTracking/GameTracking-Deadlock): the
  game's HUD files, decompiled, which the build patches.
- [ValvePython/vpk](https://github.com/ValvePython/vpk) (MIT): VPK packing.
