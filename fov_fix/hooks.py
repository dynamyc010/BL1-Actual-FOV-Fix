"""Event hooks - immediate responses to spawns, class switches, and vehicles."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from mods_base import get_pc, hook
from unrealsdk.hooks import Block, Type

from . import player
from .options import current_vehicle_fov, fov_option, vehicle_enabled_option, vehicle_fov_option
from .player import (
    apply_player_fov,
    get_vanilla_base_fov,
    is_client,
    is_driving_willow_vehicle,
    is_in_vehicle,
    is_local_pc,
    patch_melee_tracks,
    write_base_fov,
    write_desired_fov,
)
from .vehicles import apply_vehicle_fov

if TYPE_CHECKING:
    from unrealsdk.unreal import UObject


@hook("Engine.PlayerController:FixFOV")
def fix_fov(pc: UObject, *_: Any) -> type[Block] | None:
    # Vanilla resets to `default.DefaultFOV` - used e.g. when exiting vehicles
    if not is_local_pc(pc):
        return None
    player.tracking.client_bonus = 0.0
    write_base_fov(pc, fov_option.value)
    write_desired_fov(
        pc,
        fov_option.value,
        snap_angle=True,
        use_client_sentinel=is_client(pc),
    )
    return Block


@hook("WillowGame.WillowPlayerController:ApplyCharacterClassDefaults", Type.POST)
def apply_class_defaults(pc: UObject, *_: Any) -> None:
    if is_local_pc(pc):
        apply_player_fov(fov_option.value, pc)


@hook("WillowGame.WillowPlayerController:OnPlayerClassChange", Type.POST)
def player_class_change(pc: UObject, *_: Any) -> None:
    if is_local_pc(pc):
        apply_player_fov(fov_option.value, pc)


@hook("WillowGame.WillowPlayerController:SpawningProcessComplete", Type.POST)
def spawning_complete(pc: UObject, *_: Any) -> None:
    if is_local_pc(pc):
        patch_melee_tracks()
        apply_player_fov(fov_option.value, pc)


@hook("WillowGame.WillowVehicle:PostBeginPlay", Type.POST)
def vehicle_spawned(vehicle: UObject, *_: Any) -> None:
    apply_vehicle_fov(vehicle, current_vehicle_fov())


@hook("WillowGame.WillowVehicleBase:DriverEnter", Type.POST)
def driver_enter(vehicle: UObject, *_: Any) -> None:
    pc = get_pc(possibly_loading=True)
    if (
        pc is not None
        and pc.Pawn == vehicle
        and is_driving_willow_vehicle(pc)
        and vehicle_enabled_option.value
    ):
        res = apply_vehicle_fov(pc.Pawn, float(vehicle_fov_option.value))
        if res is not None:
            write_desired_fov(
                pc,
                res[1],
                snap_angle=False,
                use_client_sentinel=is_client(pc),
            )


@hook("WillowGame.WillowVehicleBase:DriverLeave", Type.POST)
def driver_leave(*_: Any) -> None:
    pc = get_pc(possibly_loading=True)
    if pc is None or is_in_vehicle(pc):
        return
    try:
        at_vanilla = abs(float(pc.DesiredFOV) - get_vanilla_base_fov(pc)) < 0.05
    except (AttributeError, TypeError, ValueError):
        at_vanilla = False
    if player.tracking.last_was_in_vehicle or at_vanilla:
        player.tracking.client_bonus = 0.0
        apply_player_fov(fov_option.value, pc, snap_angle=False)


EVENT_HOOKS = (
    fix_fov,
    apply_class_defaults,
    player_class_change,
    spawning_complete,
    vehicle_spawned,
    driver_enter,
    driver_leave,
)
