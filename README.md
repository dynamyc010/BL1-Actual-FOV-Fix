# Actual FOV Fix (for Borderlands 1 GOTY)

Sets a persistent FOV in both **singleplayer and multiplayer** (whether you are the host or a client).

In vanilla BL1, the console `fov` command only changes `DesiredFOV`. Sprinting, berserk, leaving a vehicle, Lilith/Mordecai melee animations, loading a level, respawning, and network replication from a multiplayer host all overwrite or recalculate `DesiredFOV` from other values (`DesiredFOVBaseValue`, `DefaultFOV`, etc.), snapping it back to 70.

## Features

- **FOV** slider (50–130, default 90). The cap is 130 because sprinting adds extra FOV and going near 180 breaks the image.
- **Custom Vehicle FOV** toggle and **Vehicle FOV** slider (50–150, default 100). Each vehicle keeps its vanilla afterburner zoom-out on top, capped at 170.
- **Multiplayer support (host & client):** works even as a client in someone else's lobby without the host needing the mod. Only touches your local player controller, so hosting does not affect other players.
- **Melee camera fix:** prevents Lilith and Mordecai melee animations from snapping FOV back toward 70.
- **Console integration:** the vanilla `fov <value>` console command is redirected to the mod and **saved**.
- **Diagnostics:** `fovfix <value>` console command. Run `fovfix` with no value to print current settings and live diagnostics (`Role`, `DesiredFOV`, `Base`, `Default`, `FOVAngle`, modifier count, vehicle state).
- **Clean disable:** disabling the mod restores vanilla values.

This mod applies your FOV to your local player controller, suppresses melee FOV keyframe resets, and keeps `DesiredFOV` synced every frame against host replication in co-op without altering teammates' FOV when hosting. Sprint, berserk, and vehicle afterburner zoom-out all keep working on top of your custom FOV.

## Installation

1. Install the BL1 Python SDK: <https://bl-sdk.github.io/willow1-mod-db/>
2. Download `fov_fix.sdkmod` from NexusMods (preferred, give me those juicy UDLs :)) or [GitHub Releases](../../releases), or build it from source with `python build.py`.
3. Copy `fov_fix.sdkmod` into `<game folder>/sdk_mods/`. (You can also copy the `fov_fix/` folder directly there instead.)
4. Start the game, open **Mods**, enable **FOV Fix**, and set your FOV.

> [!WARNING]
> This mod was only tested on the Borderlands 1, not Enhanced. While I do believe it should still work (and marked it as such in the project, so the SDK will still load it), I claim no responsibility for issues caused by it. 
> 
> If the FOV slider that game comes with works for you, keep using that one.

## Project Structure

| Path | Description |
| --- | --- |
| `fov_fix/pyproject.toml` | Mod metadata for `willow1-mod-manager` / `mods_base`. |
| `fov_fix/__init__.py` | Entry point, `on_enable` / `on_disable` lifecycle, and `build_mod(...)` registration. |
| `fov_fix/player.py` | Constants, shared tracking state, player controller helpers, FOV writers, and melee track patching. |
| `fov_fix/vehicles.py` | Vehicle FOV calculation and application (preserving afterburner boost). |
| `fov_fix/options.py` | Mod menu sliders/toggle, live change callbacks, vanilla `fov` redirect, and `fovfix` console command. |
| `fov_fix/sync.py` | Per-frame `PlayerTick` and `PostRender` sync hooks (client, host/SP, vehicle). |
| `fov_fix/hooks.py` | Spawn, class change, `FixFOV`, and vehicle enter/leave event hooks. |
| `build.py` | Zero-dependency packager that creates `dist/fov_fix.sdkmod`. |

## Building

No external dependencies are required:

```bash
python build.py
```

`build.py` outputs `dist/fov_fix.sdkmod` with `fov_fix/` at the archive root, excluding `__pycache__` and OS/bytecode files.

## Notes

- Client side only, so it works in co-op without other players needing it.
- ADS/scope zoom keeps the vanilla absolute zoom FOVs.

## License

Licensed under the [GNU General Public License v3.0](LICENSE).
