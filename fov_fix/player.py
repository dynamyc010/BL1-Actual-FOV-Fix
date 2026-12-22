"""Constants, tracking state, player controller helpers, FOV writers, and melee track fixes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import unrealsdk
from mods_base import get_pc
from unrealsdk.unreal import notify_changes

if TYPE_CHECKING:
    from mods_base import Mod
    from unrealsdk.unreal import UObject

# Going above ~130 on foot makes sprint (+FOV) approach 180, which breaks the projection.
MIN_FOV = 50
MAX_FOV = 130
MAX_VEHICLE_FOV = 170
MAX_EFFECTIVE_FOV = 170.0
ROLE_AUTHORITY = 3

# On multiplayer clients, offset DesiredFOV by an imperceptible 0.003 deg
# so server replication (e.g. 70.0, 85.0, 90.0) always differs from our own written
# value even when the user picks the same integer on the slider.
CLIENT_SENTINEL = 0.003
CLIENT_DIFF_EPS = 0.001

MELEE_FOV_TRACKS: tuple[str, ...] = (
    "weap_camera_animations.Melee.melee_lilith:InterpGroup_3.InterpTrackFloatProp_0",
    "weap_camera_animations.Melee.melee_mordacai:InterpGroup_2.InterpTrackFloatProp_0",
)


@dataclass
class TrackingState:
    tracked_pc_addr: int | None = None
    last_was_in_vehicle: bool = False
    end_of_frame_desired: float | None = None
    end_of_frame_mod_stack: tuple[int, ...] = ()
    client_server_base: float = 70.0
    client_bonus: float = 0.0

    def reset(self) -> None:
        self.tracked_pc_addr = None
        self.last_was_in_vehicle = False
        self.end_of_frame_desired = None
        self.end_of_frame_mod_stack = ()
        self.client_server_base = 70.0
        self.client_bonus = 0.0


tracking = TrackingState()
mod: Mod | None = None

_original_melee_props: dict[str, tuple[UObject, str]] = {}
_vehicle_class: UObject | None = None
_willow_vehicle_class: UObject | None = None


def save_settings() -> None:
    if mod is not None:
        mod.save_settings()


def get_vehicle_class() -> UObject:
    global _vehicle_class
    if _vehicle_class is None:
        _vehicle_class = unrealsdk.find_class("Vehicle")
    return _vehicle_class


def get_willow_vehicle_class() -> UObject:
    global _willow_vehicle_class
    if _willow_vehicle_class is None:
        _willow_vehicle_class = unrealsdk.find_class("WillowVehicle")
    return _willow_vehicle_class


def is_local_pc(pc: UObject) -> bool:
    local = get_pc(possibly_loading=True)
    return local is not None and pc == local


def is_in_vehicle(pc: UObject) -> bool:
    pawn = pc.Pawn
    return pawn is not None and pawn.Class._inherits(get_vehicle_class())


def is_driving_willow_vehicle(pc: UObject) -> bool:
    pawn = pc.Pawn
    return pawn is not None and pawn.Class._inherits(get_willow_vehicle_class())


def is_client(pc: UObject) -> bool:
    try:
        return int(pc.Role) < ROLE_AUTHORITY
    except (AttributeError, TypeError, ValueError):
        return False


def get_vanilla_base_fov(pc: UObject) -> float:
    try:
        class_def = pc.PlayerClass
        if class_def is not None:
            return float(class_def.FOV)
    except (AttributeError, TypeError, ValueError):
        pass
    try:
        return float(pc.Class.ClassDefaultObject.DefaultFOV)
    except (AttributeError, TypeError, ValueError):
        return 70.0


def is_zoomed(pc: UObject) -> bool:
    try:
        return bool(pc.IsZoomed())
    except Exception:  # noqa: BLE001
        return False


def is_cinematic(pc: UObject) -> bool:
    try:
        return bool(getattr(pc, "bCinematicMode", False))
    except Exception:  # noqa: BLE001
        return False


def get_mod_stack_sig(pc: UObject) -> tuple[int, ...]:
    try:
        stack = pc.DesiredFOVModifierStack
        if not stack:
            return ()
        return tuple(m._get_address() for m in stack)
    except Exception:  # noqa: BLE001
        return ()


def is_berserking(pc: UObject) -> bool:
    try:
        pawn = pc.Pawn
        return pawn is not None and bool(pawn.IsBerserk())
    except Exception:  # noqa: BLE001
        return False


def write_base_fov(pc: UObject, value: float) -> None:
    """Writes the FOV into the local PlayerController base/default slots."""
    value = float(value)
    try:
        need_default = abs(float(pc.DefaultFOV) - value) > 0.01
    except (AttributeError, TypeError, ValueError):
        need_default = True
    try:
        need_base = abs(float(pc.DesiredFOVBaseValue) - value) > 0.01
    except (AttributeError, TypeError, ValueError):
        need_base = True

    if not (need_default or need_base):
        return

    with notify_changes():
        if need_default:
            pc.DefaultFOV = value
        if need_base:
            pc.DesiredFOVBaseValue = value


def write_desired_fov(
    pc: UObject,
    value: float,
    *,
    snap_angle: bool = False,
    use_client_sentinel: bool = False,
) -> float:
    """Writes `DesiredFOV` (and optionally snaps `FOVAngle` when not zoomed) and updates tracking."""
    target = float(value)
    written = target + CLIENT_SENTINEL if use_client_sentinel else target

    try:
        need_desired = abs(float(pc.DesiredFOV) - written) > 0.0001
    except (AttributeError, TypeError, ValueError):
        need_desired = True

    need_angle = snap_angle and not is_zoomed(pc)
    if need_desired or need_angle:
        with notify_changes():
            if need_desired:
                pc.DesiredFOV = written
            if need_angle:
                pc.FOVAngle = target

    tracking.end_of_frame_desired = written
    tracking.end_of_frame_mod_stack = get_mod_stack_sig(pc)
    return written


def apply_player_fov(
    target_fov: float,
    pc: UObject | None = None,
    *,
    snap_angle: bool = True,
) -> None:
    """Applies the on-foot FOV to the (local) player controller."""
    if pc is None:
        pc = get_pc(possibly_loading=True)
    if pc is None:
        return

    target = float(target_fov)
    write_base_fov(pc, target)
    # Don't stomp the vehicle camera while driving, it gets fixed when you get out
    if not is_in_vehicle(pc):
        write_desired_fov(
            pc,
            target,
            snap_angle=snap_angle,
            use_client_sentinel=is_client(pc),
        )


def patch_melee_tracks() -> None:
    """Prevents Lilith and Mordecai melee camera animations from resetting FOV toward 70."""
    for path in MELEE_FOV_TRACKS:
        try:
            track = unrealsdk.find_object("InterpTrackFloatProp", path)
        except ValueError:
            continue
        if track is None:
            continue
        try:
            prop_name = str(track.PropertyName)
        except AttributeError:
            continue
        if prop_name:
            if path not in _original_melee_props:
                _original_melee_props[path] = (track, prop_name)
            else:
                _original_melee_props[path] = (track, _original_melee_props[path][1])
            track.PropertyName = ""


def restore_melee_tracks() -> None:
    for track, orig_prop in _original_melee_props.values():
        try:
            track.PropertyName = orig_prop
        except Exception:  # noqa: BLE001 - object may have been garbage collected
            pass
    _original_melee_props.clear()
