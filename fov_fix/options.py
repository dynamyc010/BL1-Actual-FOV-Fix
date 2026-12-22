"""Mod menu options, live callbacks, and console commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from mods_base import command, get_pc, hook
from mods_base.options import BaseOption, BoolOption, SliderOption
from unrealsdk import logging
from unrealsdk.hooks import Block

from . import player
from .player import (
    MAX_EFFECTIVE_FOV,
    MAX_FOV,
    MAX_VEHICLE_FOV,
    MIN_FOV,
    ROLE_AUTHORITY,
    get_mod_stack_sig,
    is_client,
    is_in_vehicle,
    is_local_pc,
    write_base_fov,
    write_desired_fov,
)
from .vehicles import apply_all_vehicles

if TYPE_CHECKING:
    import argparse

    from unrealsdk.unreal import UObject


def _on_fov_change(_: BaseOption, new_value: float) -> None:
    # Option value isn't updated until after this callback, so apply the new value explicitly
    pc = get_pc(possibly_loading=True)
    if pc is None:
        return
    val = float(new_value)
    write_base_fov(pc, val)
    if not is_in_vehicle(pc):
        client = is_client(pc)
        effective = min(
            MAX_EFFECTIVE_FOV,
            val + (player.tracking.client_bonus if client else 0.0),
        )
        write_desired_fov(
            pc,
            effective,
            snap_angle=True,
            use_client_sentinel=client,
        )


# on-change callbacks run *before* the option's value is updated, so use the passed value.
def _on_vehicle_toggle(_: BaseOption, enabled: bool) -> None:
    apply_all_vehicles(float(vehicle_fov_option.value) if enabled else None)


def _on_vehicle_fov_change(_: BaseOption, new_value: float) -> None:
    if vehicle_enabled_option.value:
        apply_all_vehicles(float(new_value))


fov_option = SliderOption(
    "FOV",
    90,
    MIN_FOV,
    MAX_FOV,
    1,
    True,
    description=(
        "Your on-foot field of view. Vanilla is 70. "
        "Works in singleplayer and multiplayer (host & client) "
        "through sprinting, vehicles, level loads, respawns, etc. "
        "Sprint/berserk still add their usual zoom-out on top of this."
    ),
    on_change_while_enabled=_on_fov_change,
)

vehicle_enabled_option = BoolOption(
    "Custom Vehicle FOV",
    True,
    description="If disabled, vehicles keep their vanilla camera FOV.",
    on_change_while_enabled=_on_vehicle_toggle,
)

vehicle_fov_option = SliderOption(
    "Vehicle FOV",
    100,
    MIN_FOV,
    150,
    1,
    True,
    description=(
        "Field of view while driving. The afterburner/boost zoom-out is kept on top of this"
        f" (capped at {MAX_VEHICLE_FOV})."
    ),
    on_change_while_enabled=_on_vehicle_fov_change,
)


def current_vehicle_fov() -> float | None:
    return float(vehicle_fov_option.value) if vehicle_enabled_option.value else None


def set_fov_from_console(value: float) -> None:
    clamped = max(MIN_FOV, min(MAX_FOV, round(value)))
    fov_option.value = clamped
    player.save_settings()
    logging.info(f"[Actual FOV Fix] FOV set to {clamped}")


@hook("Engine.PlayerController:FOV")
def console_fov(pc: UObject, args: Any, *_: Any) -> type[Block] | None:
    """Makes the vanilla `fov <value>` console command set (and save) this mod's FOV instead."""
    if not is_local_pc(pc):
        return None
    value = float(args.F)
    if value <= 0:
        return None
    set_fov_from_console(value)
    return Block


@command(
    "fovfix",
    description=f"Sets the persistent on-foot FOV ({MIN_FOV}-{MAX_FOV}). No args prints diagnostics.",
)
def fovfix_command(args: argparse.Namespace) -> None:
    if args.value is None:
        logging.info(
            f"[Actual FOV Fix] FOV: {fov_option.value}, Vehicle FOV: {vehicle_fov_option.value}"
            f" ({'on' if vehicle_enabled_option.value else 'off'})",
        )
        pc = get_pc(possibly_loading=True)
        if pc is not None:
            try:
                role = int(pc.Role)
                desired = float(pc.DesiredFOV)
                base = float(pc.DesiredFOVBaseValue)
                default = float(pc.DefaultFOV)
                angle = float(pc.FOVAngle)
                mods_count = len(get_mod_stack_sig(pc))
                in_veh = is_in_vehicle(pc)
                logging.info(
                    f"[Actual FOV Fix] Role={role} ({'client' if role < ROLE_AUTHORITY else 'host/sp'}), "
                    f"DesiredFOV={desired:.3f}, Base={base:.1f}, Default={default:.1f}, "
                    f"FOVAngle={angle:.1f}, Mods={mods_count}, InVehicle={in_veh}",
                )
            except Exception as exc:  # noqa: BLE001
                logging.info(f"[Actual FOV Fix] Diagnostics unavailable: {exc}")
        return
    set_fov_from_console(args.value)


fovfix_command.add_argument("value", type=float, nargs="?", default=None)

ALL_OPTIONS: tuple[BaseOption, ...] = (
    fov_option,
    vehicle_enabled_option,
    vehicle_fov_option,
)
CONSOLE_HOOKS = (console_fov,)
ALL_COMMANDS = (fovfix_command,)
