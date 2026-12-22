"""Per-frame sync hooks - catch C++ network replication and late-frame resets."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from mods_base import get_pc, hook
from unrealsdk.hooks import Type

from . import player
from .options import fov_option, vehicle_enabled_option, vehicle_fov_option
from .player import (
    CLIENT_DIFF_EPS,
    MAX_EFFECTIVE_FOV,
    MAX_VEHICLE_FOV,
    MIN_FOV,
    get_mod_stack_sig,
    get_vanilla_base_fov,
    is_berserking,
    is_cinematic,
    is_client,
    is_driving_willow_vehicle,
    is_in_vehicle,
    is_local_pc,
    write_base_fov,
    write_desired_fov,
)
from .vehicles import apply_vehicle_fov

if TYPE_CHECKING:
    from unrealsdk.unreal import UObject


def _sync_vehicle_fov(
    pc: UObject,
    target_fov: float,
    *,
    client: bool,
    is_new_pc: bool,
    entered_vehicle: bool,
) -> None:
    write_base_fov(pc, target_fov)
    if not (is_driving_willow_vehicle(pc) and vehicle_enabled_option.value):
        return

    res = apply_vehicle_fov(pc.Pawn, float(vehicle_fov_option.value))
    if res is None:
        return

    arch_default, new_default = res
    if entered_vehicle or is_new_pc:
        write_desired_fov(
            pc,
            new_default,
            snap_angle=is_new_pc,
            use_client_sentinel=client,
        )
    elif client:
        raw_desired = float(pc.DesiredFOV)
        end_desired = player.tracking.end_of_frame_desired
        if end_desired is None or abs(raw_desired - end_desired) > CLIENT_DIFF_EPS:
            veh_boost = max(0.0, raw_desired - arch_default)
            veh_desired = min(MAX_VEHICLE_FOV, new_default + veh_boost)
            write_desired_fov(pc, veh_desired, use_client_sentinel=True)
        elif (
            abs(raw_desired - arch_default) < 0.05
            and abs(new_default - arch_default) > 0.5
        ):
            write_desired_fov(pc, new_default, use_client_sentinel=True)


def _sync_client_fov(
    pc: UObject,
    target_fov: float,
    vanilla_base: float,
    *,
    is_new_pc: bool,
    exited_vehicle: bool,
) -> None:
    tracking = player.tracking
    raw_desired = float(pc.DesiredFOV)
    raw_base = float(pc.DesiredFOVBaseValue)
    mod_stack = get_mod_stack_sig(pc)

    if is_new_pc or exited_vehicle:
        tracking.client_bonus = 0.0
        if abs(raw_base - target_fov) > 0.01 and abs(raw_base - vanilla_base) < 60.0:
            tracking.client_server_base = raw_base
        write_base_fov(pc, target_fov)
        write_desired_fov(
            pc,
            target_fov,
            snap_angle=is_new_pc,
            use_client_sentinel=True,
        )
        return

    base_replicated = abs(raw_base - target_fov) > 0.01
    if base_replicated:
        tracking.client_server_base = raw_base
        write_base_fov(pc, target_fov)
    elif abs(float(pc.DefaultFOV) - target_fov) > 0.01:
        write_base_fov(pc, target_fov)

    desired_changed = (
        tracking.end_of_frame_desired is None
        or abs(raw_desired - tracking.end_of_frame_desired) > CLIENT_DIFF_EPS
    )
    stack_changed = mod_stack != tracking.end_of_frame_mod_stack

    if desired_changed:
        if stack_changed and not base_replicated:
            # Local client-predicted attribute recalculation ran on top of target_fov
            if (
                len(mod_stack) == 0
                and abs(raw_desired - tracking.client_server_base) < 0.05
                and abs(target_fov - tracking.client_server_base) > 0.5
            ):
                bonus = 0.0
            else:
                bonus = max(0.0, raw_desired - target_fov)
        else:
            # Server replication overwrote DesiredFOV relative to client_server_base
            bonus = max(0.0, raw_desired - tracking.client_server_base)

        tracking.client_bonus = bonus
        effective = min(MAX_EFFECTIVE_FOV, max(float(MIN_FOV), target_fov + bonus))
        write_desired_fov(pc, effective, use_client_sentinel=True)
    elif (
        abs(raw_desired - vanilla_base) < CLIENT_DIFF_EPS
        and abs(target_fov - vanilla_base) > 0.5
    ):
        tracking.client_bonus = 0.0
        write_desired_fov(pc, target_fov, use_client_sentinel=True)


def _sync_authority_fov(
    pc: UObject,
    target_fov: float,
    vanilla_base: float,
    *,
    is_new_pc: bool,
    exited_vehicle: bool,
) -> None:
    if is_new_pc or exited_vehicle:
        write_base_fov(pc, target_fov)
        write_desired_fov(
            pc,
            target_fov,
            snap_angle=is_new_pc,
            use_client_sentinel=False,
        )
        return

    raw_desired = float(pc.DesiredFOV)
    raw_base = float(pc.DesiredFOVBaseValue)
    mod_stack = get_mod_stack_sig(pc)

    if abs(raw_base - target_fov) > 0.01 or abs(float(pc.DefaultFOV) - target_fov) > 0.01:
        write_base_fov(pc, target_fov)
        if abs(raw_desired - raw_base) < 0.05:
            write_desired_fov(pc, target_fov, use_client_sentinel=False)
    elif (
        abs(raw_desired - vanilla_base) < 0.05
        and abs(target_fov - vanilla_base) > 0.5
        and len(mod_stack) == 0
        and not is_berserking(pc)
    ):
        write_desired_fov(pc, target_fov, use_client_sentinel=False)


@hook("WillowGame.WillowPlayerController:PlayerTick", Type.PRE)
def player_tick(pc: UObject, *_: Any) -> None:
    if not is_local_pc(pc):
        return

    tracking = player.tracking
    if pc.Pawn is None or is_cinematic(pc):
        tracking.reset()
        return

    pc_addr = pc._get_address()
    if pc_addr != tracking.tracked_pc_addr:
        tracking.reset()
        tracking.tracked_pc_addr = pc_addr
        tracking.client_server_base = get_vanilla_base_fov(pc)
        is_new_pc = True
    else:
        is_new_pc = False

    target_fov = float(fov_option.value)
    vanilla_base = get_vanilla_base_fov(pc)
    client = is_client(pc)
    in_vehicle = is_in_vehicle(pc)

    exited_vehicle = tracking.last_was_in_vehicle and not in_vehicle
    entered_vehicle = (not tracking.last_was_in_vehicle) and in_vehicle
    tracking.last_was_in_vehicle = in_vehicle

    if in_vehicle:
        _sync_vehicle_fov(
            pc,
            target_fov,
            client=client,
            is_new_pc=is_new_pc,
            entered_vehicle=entered_vehicle,
        )
        return

    if client:
        _sync_client_fov(
            pc,
            target_fov,
            vanilla_base,
            is_new_pc=is_new_pc,
            exited_vehicle=exited_vehicle,
        )
        return

    _sync_authority_fov(
        pc,
        target_fov,
        vanilla_base,
        is_new_pc=is_new_pc,
        exited_vehicle=exited_vehicle,
    )


@hook("Engine.GameViewportClient:PostRender", Type.POST)
def post_render(*_: Any) -> None:
    pc = get_pc(possibly_loading=True)
    if pc is None or pc.Pawn is None or is_cinematic(pc):
        return

    tracking = player.tracking
    if pc._get_address() != tracking.tracked_pc_addr:
        return

    if not is_in_vehicle(pc):
        target_fov = float(fov_option.value)
        vanilla_base = get_vanilla_base_fov(pc)
        client = is_client(pc)

        if (
            abs(float(pc.DesiredFOVBaseValue) - target_fov) > 0.01
            or abs(float(pc.DefaultFOV) - target_fov) > 0.01
        ):
            write_base_fov(pc, target_fov)

        raw_desired = float(pc.DesiredFOV)
        reset_eps = CLIENT_DIFF_EPS if client else 0.05
        if (
            abs(raw_desired - vanilla_base) < reset_eps
            and abs(target_fov - vanilla_base) > 0.5
            and not is_berserking(pc)
        ):
            tracking.client_bonus = 0.0
            write_desired_fov(pc, target_fov, use_client_sentinel=client)

    tracking.end_of_frame_desired = float(pc.DesiredFOV)
    tracking.end_of_frame_mod_stack = get_mod_stack_sig(pc)


SYNC_HOOKS = (player_tick, post_render)
