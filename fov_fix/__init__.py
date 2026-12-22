"""
Actual FOV Fix - Borderlands 1 (Python SDK / willow1-mod-manager).

Why the vanilla FOV keeps resetting (including in multiplayer)
-------------------------------------------------------------
BL1 stores the camera FOV in several places, and different events overwrite different ones:

* `PlayerController.DesiredFOV`           - target FOV interpolated into `FOVAngle`.
* `PlayerController.DesiredFOVBaseValue`  - the attribute base value; sprinting (`DoubleTime`),
                                            skills, etc. recalculate `DesiredFOV` from this.
* `PlayerController.DefaultFOV`           - `FixFOV()` resets to `default.DefaultFOV` (e.g. when
                                            exiting a vehicle).
* `PlayerClassDefinition.FOV`             - re-applied by `ApplyCharacterClassDefaults` on spawn,
                                            level load and class change.
* Melee camera `InterpTrackFloatProp`     - Lilith / Mordecai melee animations keyframe FOV back
                                            toward 70.
* **Multiplayer network replication**     - in co-op, the Host runs `DoubleTime` and other skills
                                            authoritatively against the Host's copy of the client's
                                            `WillowPlayerController` (whose base is 70) and
                                            replicates `DesiredFOV` directly into client memory in
                                            C++ (`NetDriver::TickDispatch`), bypassing script hooks.

This mod sets the local player controller's FOV slots (never mutating shared `PlayerClassDefinition`
or CDO defaults so hosting co-op never changes teammates' FOV), patches melee FOV tracks while
enabled, and keeps `DesiredFOV` synced every frame across both singleplayer/host and multiplayer
client replication while preserving sprint, berserk, and afterburner zoom-out on top.
"""

from __future__ import annotations

from mods_base import build_mod, get_pc
from unrealsdk.unreal import notify_changes

from . import player
from .hooks import EVENT_HOOKS
from .options import ALL_COMMANDS, ALL_OPTIONS, CONSOLE_HOOKS, current_vehicle_fov, fov_option
from .player import (
    apply_player_fov,
    get_vanilla_base_fov,
    is_in_vehicle,
    patch_melee_tracks,
    restore_melee_tracks,
)
from .sync import SYNC_HOOKS
from .vehicles import apply_all_vehicles

__all__: tuple[str, ...] = ("mod",)


def on_enable() -> None:
    player.tracking.reset()
    patch_melee_tracks()
    apply_player_fov(fov_option.value)
    apply_all_vehicles(current_vehicle_fov())


def on_disable() -> None:
    # Hooks are already removed at this point, so vanilla FixFOV will run below
    restore_melee_tracks()

    pc = get_pc(possibly_loading=True)
    if pc is not None:
        vanilla = get_vanilla_base_fov(pc)
        with notify_changes():
            pc.DefaultFOV = vanilla
            pc.DesiredFOVBaseValue = vanilla
        if not is_in_vehicle(pc):
            pc.FixFOV()

    apply_all_vehicles(None)
    player.tracking.reset()


mod = build_mod(
    options=ALL_OPTIONS,
    hooks=(*SYNC_HOOKS, *EVENT_HOOKS, *CONSOLE_HOOKS),
    commands=ALL_COMMANDS,
    on_enable=on_enable,
    on_disable=on_disable,
)
player.mod = mod
