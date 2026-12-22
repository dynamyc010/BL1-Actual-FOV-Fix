"""Vehicle camera FOV helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

import unrealsdk
from mods_base import get_pc

from .player import MAX_VEHICLE_FOV, is_client, is_driving_willow_vehicle, write_desired_fov

if TYPE_CHECKING:
    from unrealsdk.unreal import UObject


def is_live_actor(obj: UObject) -> bool:
    """True for actors actually spawned in a level (i.e. not archetypes / class defaults)."""
    outer = obj.Outer
    return outer is not None and outer.Class.Name == "Level"


def get_vehicle_target_fovs(
    vehicle: UObject,
    custom_fov: float | None,
) -> tuple[float, float | None, float, float | None] | None:
    archetype = vehicle.ObjectArchetype
    if archetype is None:
        return None
    try:
        arch_default = float(archetype.DefaultFOV)
    except AttributeError:
        return None

    new_default = arch_default if custom_fov is None else float(custom_fov)

    # Not every vehicle class has an afterburner. Keep each vehicle's vanilla boost amount, but
    # apply it on top of the new FOV.
    try:
        arch_afterburner = float(archetype.AfterburnerMaxFOV)
    except AttributeError:
        return arch_default, None, new_default, None

    if custom_fov is None:
        new_afterburner = arch_afterburner
    else:
        boost = max(0.0, arch_afterburner - arch_default)
        new_afterburner = min(MAX_VEHICLE_FOV, new_default + boost)

    return arch_default, arch_afterburner, new_default, new_afterburner


def apply_vehicle_fov(
    vehicle: UObject,
    custom_fov: float | None,
) -> tuple[float, float] | None:
    """
    Sets a vehicle's camera FOV.

    Args:
        vehicle: The vehicle actor.
        custom_fov: The FOV to use, or None to restore the vanilla (archetype) values.
    Returns:
        `(arch_default, new_default)` if the vehicle exposes `DefaultFOV`, else `None`.
    """
    targets = get_vehicle_target_fovs(vehicle, custom_fov)
    if targets is None:
        return None
    arch_default, _, new_default, new_afterburner = targets

    try:
        if abs(float(vehicle.DefaultFOV) - new_default) > 0.01:
            vehicle.DefaultFOV = new_default
    except AttributeError:
        return None

    if new_afterburner is not None:
        try:
            if abs(float(vehicle.AfterburnerMaxFOV) - new_afterburner) > 0.01:
                vehicle.AfterburnerMaxFOV = new_afterburner
        except AttributeError:
            pass

    return arch_default, new_default


def apply_all_vehicles(custom_fov: float | None) -> None:
    for vehicle in unrealsdk.find_all("WillowVehicle", exact=False):
        if not is_live_actor(vehicle):
            continue
        apply_vehicle_fov(vehicle, custom_fov)

    pc = get_pc(possibly_loading=True)
    if pc is not None and is_driving_willow_vehicle(pc):
        try:
            veh_default = float(pc.Pawn.DefaultFOV)
        except AttributeError:
            return
        write_desired_fov(
            pc,
            veh_default,
            snap_angle=True,
            use_client_sentinel=(custom_fov is not None and is_client(pc)),
        )
