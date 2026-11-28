"""Short-paw palm-slap state machine, idle snacking mode, body rock physics, and particles for ShibaKey V2."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import random

from core.config import ShibaV2Config
from core.desk_layout import (
    BASE_WIDTH,
    DeskLayoutV2,
    SkinDescriptor,
    SkinRig,
    build_desk_layout,
    get_skin_rig,
    resolve_key_target,
    resolve_skin_descriptor,
)
from core.input_listener import KeyInputEvent, MouseInputEvent


IDLE_SNACK_THRESHOLD_SECS = 3.2


@dataclass
class KeyBubble:
    label: str
    x: float
    y: float
    age: float = 0.0
    duration: float = 0.82


@dataclass
class FloatingHeart:
    x: float
    y: float
    vx: float
    vy: float
    scale: float
    age: float = 0.0
    duration: float = 1.0


@dataclass
class SweatDrop:
    x: float
    y: float
    vx: float
    vy: float
    scale: float
    age: float = 0.0
    duration: float = 0.6


@dataclass
class ShortPawState:
    """Short stubby Shiba paw state with raised pad pose vs palm-slap down pose."""

    palm_x: float
    palm_y: float
    target_x: float
    target_y: float
    raised: bool = False  # True -> show paw-pads lifted pose; False -> chubby 3-toed palm down
    slap_timer: float = 0.0  # >0 during active palm-down slap squash & impact burst
    hover_timer: float = 0.0  # >0 keeps paw cocked up ready for next rapid slap


def _approach(current: float, target: float, speed: float, dt: float) -> float:
    return current + (target - current) * (1.0 - math.exp(-speed * dt))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class ShibaV2State:
    """Simulation state: short puppy paws slapping keyboard/mouse, optional idle-snack skins, rush & petting modes."""

    def __init__(self, config: ShibaV2Config, today_iso: str = "") -> None:
        self.config = config.sanitized()
        self.skin_desc: SkinDescriptor = resolve_skin_descriptor(self.config.skin, self.config.coat)
        self.rig: SkinRig = get_skin_rig(self.config.skin, self.config.coat)
        self.layout: DeskLayoutV2 = build_desk_layout(self.config.mouse_hand)
        self.time: float = 0.0

        self.pressed_keys: set[str] = set()
        self.key_press_glow: dict[str, float] = {}
        self.mouse_left_down: bool = False
        self.mouse_right_down: bool = False
        self.mouse_middle_down: bool = False
        self.wheel_pulse: float = 0.0
        self.wheel_dir: int = 0

        # Cursor gaze & tight mouse slide
        self.eye_look_x: float = 0.0
        self.eye_look_y: float = 0.0
        self.target_look_x: float = 0.0
        self.target_look_y: float = 0.0
        self.mouse_nx: float = 0.5
        self.mouse_ny: float = 0.5
        self.smooth_mouse_nx: float = 0.5
        self.smooth_mouse_ny: float = 0.5
        self._last_screen_cursor: tuple[float, float] | None = None

        # Activity & Rush ("急柴") tracking — starts at -10s so idle-snack skins launch in their snacking pose!
        self._key_times_rush: deque[float] = deque()
        self._key_times_apm: deque[float] = deque()
        self.last_key_time: float = -10.0
        self.last_mouse_time: float = -10.0
        self.apm: float = 0.0
        self.rush_level: float = 0.0
        self.today_date: str = today_iso or self.config.today_date
        self.today_key_count: int = self.config.today_key_count
        self.counter_dirty: bool = False

        # Whole-body puppy bounce, subtle lean toward slapping hand, blink, tail
        self.body_bob: float = 0.0
        self.body_lean_deg: float = 0.0
        self.target_lean_deg: float = 0.0
        self._slap_dip: float = 0.0
        self.blink_amount: float = 0.0
        self._next_blink_at: float = 2.6
        self._blink_timer: float = 0.0
        self.tail_phase: float = 0.0
        self.idle_smile: bool = False

        # Petting
        self.pet_energy: float = 0.0
        self._last_local_cursor: tuple[float, float] | None = None
        self._heart_cooldown: float = 0.0
        self._sweat_cooldown: float = 0.0
        self._alt_toggle: bool = False
        self._rng = random.Random(2026)

        lx, ly = self._clamp_short_paw_target("left", *self._rest_palm_pos("left"))
        rx, ry = self._clamp_short_paw_target("right", *self._rest_palm_pos("right"))
        # Note: self.left_paw is the viewer-left paw (Shiba's anatomical RIGHT hand!),
        # and self.right_paw is the viewer-right paw (Shiba's anatomical LEFT hand!).
        self.left_paw = ShortPawState(palm_x=lx, palm_y=ly, target_x=lx, target_y=ly)
        self.right_paw = ShortPawState(palm_x=rx, palm_y=ry, target_x=rx, target_y=ry)

        self.bubbles: list[KeyBubble] = []
        self.hearts: list[FloatingHeart] = []
        self.sweats: list[SweatDrop] = []

    @property
    def idle_snacking(self) -> bool:
        """True when an idle-snack-capable custom skin (one that ships body_snack) is in its relaxed snacking pose."""
        if not self.rig.supports_idle_snack:
            return False
        if self.pet_energy > 0.25 or self.rush_level >= 0.15:
            return False
        if self.pressed_keys or self.mouse_left_down or self.mouse_right_down or self.mouse_middle_down:
            return False
        idle_secs = min(self.time - self.last_key_time, self.time - self.last_mouse_time)
        return idle_secs > IDLE_SNACK_THRESHOLD_SECS

    def refresh_rig(self) -> None:
        """Reload SkinDescriptor & SkinRig (e.g. after asset build) and re-clamp paws."""
        self.skin_desc = resolve_skin_descriptor(self.config.skin, self.config.coat)
        self.rig = get_skin_rig(self.config.skin, self.config.coat)
        lx, ly = self._clamp_short_paw_target("left", *self._rest_palm_pos("left"))
        rx, ry = self._clamp_short_paw_target("right", *self._rest_palm_pos("right"))
        self.left_paw.target_x, self.left_paw.target_y = lx, ly
        self.right_paw.target_x, self.right_paw.target_y = rx, ry

    def apply_config(self, config: ShibaV2Config) -> None:
        clean = config.sanitized()
        new_desc = resolve_skin_descriptor(clean.skin, clean.coat)
        hand_changed = clean.mouse_hand != self.layout.mouse_hand
        skin_changed = new_desc.id != self.skin_desc.id
        self.config = clean
        if skin_changed:
            self.skin_desc = new_desc
            self.rig = get_skin_rig(clean.skin, clean.coat)
        if hand_changed or skin_changed:
            self.layout = build_desk_layout(clean.mouse_hand)
            lx, ly = self._clamp_short_paw_target("left", *self._rest_palm_pos("left"))
            rx, ry = self._clamp_short_paw_target("right", *self._rest_palm_pos("right"))
            self.left_paw.target_x, self.left_paw.target_y = lx, ly
            self.right_paw.target_x, self.right_paw.target_y = rx, ry
            if skin_changed or hand_changed:
                self.left_paw.palm_x, self.left_paw.palm_y = lx, ly
                self.right_paw.palm_x, self.right_paw.palm_y = rx, ry

    def reset_today_count(self, today_iso: str) -> None:
        self.today_date = today_iso
        self.today_key_count = 0
        self.counter_dirty = True

    def ensure_today_date(self, today_iso: str) -> None:
        if today_iso and self.today_date != today_iso:
            self.today_date = today_iso
            self.today_key_count = 0
            self.counter_dirty = True

    def current_mouse_center(self) -> tuple[float, float]:
        """Mini mouse slides within a compact ±11px x, ±6px y range right under Shiba's mouse paw."""
        mx = self.layout.mouse_base_cx + (self.smooth_mouse_nx - 0.5) * 22.0
        my = self.layout.mouse_base_cy + (self.smooth_mouse_ny - 0.5) * 12.0
        return (mx, my)

    def _rest_palm_pos(self, viewer_side: str) -> tuple[float, float]:
        """Short stubby resting palm coordinates right over keyboard and mouse."""
        mx, my = self.current_mouse_center()
        if self.layout.mouse_side == "left":
            # Default: Shiba's right hand (viewer-left) holds left mouse; Shiba's left hand (viewer-right) over right keyboard!
            if viewer_side == "left":
                return (mx + 4.0, my - 10.0)
            return (256.0, 260.0)
        else:
            # Mirrored: Shiba's right hand (viewer-left) over left keyboard; Shiba's left hand (viewer-right) holds right mouse!
            if viewer_side == "left":
                return (160.0, 260.0)
            return (mx - 4.0, my - 10.0)

    def _clamp_short_paw_target(self, viewer_side: str, tx: float, ty: float) -> tuple[float, float]:
        """Strictly bound reach around wrist socket so Shiba's short paws NEVER stretch long!"""
        wx = self.rig.left_wrist_x if viewer_side == "left" else self.rig.right_wrist_x
        wy = self.rig.left_wrist_y if viewer_side == "left" else self.rig.right_wrist_y
        dx = _clamp(tx - wx, -36.0, 36.0)
        dy = _clamp(ty - wy, 20.0, 48.0)
        return (wx + dx, wy + dy)

    def _choose_slapping_paw(self, key_hand: str) -> str:
        """Pick which viewer-side short paw slaps a key; keep mouse paw holding mouse during normal typing."""
        mouse_viewer_side = self.layout.mouse_side
        kb_viewer_side = "right" if mouse_viewer_side == "left" else "left"
        mouse_busy = (
            (self.time - self.last_mouse_time) < 1.1
            or self.mouse_left_down
            or self.mouse_right_down
        )
        if mouse_busy:
            return kb_viewer_side
        # During high-speed Rush ('急柴') frenzy when mouse is idle, alternate both short paws!
        if self.rush_level >= 0.45:
            self._alt_toggle = not self._alt_toggle
            return "left" if self._alt_toggle else "right"
        # Normal typing: slap directly with the keyboard-side paw while mouse paw rests on the mouse!
        return kb_viewer_side

    def process_input_events(
        self,
        events: list[KeyInputEvent | MouseInputEvent],
        today_iso: str = "",
    ) -> None:
        if today_iso:
            self.ensure_today_date(today_iso)
        for ev in events:
            if isinstance(ev, KeyInputEvent):
                self._handle_key_event(ev)
            elif isinstance(ev, MouseInputEvent):
                self._handle_mouse_event(ev)

    def _handle_key_event(self, ev: KeyInputEvent) -> None:
        if not ev.is_down:
            self.pressed_keys.discard(ev.code)
            return
        if ev.code in self.pressed_keys:
            return

        self.pressed_keys.add(ev.code)
        self.last_key_time = self.time
        self._key_times_rush.append(self.time)
        self._key_times_apm.append(self.time)
        self.today_key_count += 1
        self.counter_dirty = True

        spec, bubble_label = resolve_key_target(self.layout, ev.code)
        self.key_press_glow[spec.code] = 1.0

        paw_side = self._choose_slapping_paw(spec.hand)
        paw = self.left_paw if paw_side == "left" else self.right_paw

        # Map key position softly into the paw's short natural slap zone on the keyboard!
        tx, ty = self._clamp_short_paw_target(paw_side, spec.cx, spec.cy - 2.0)
        paw.target_x = tx
        paw.target_y = ty
        paw.palm_x = 0.35 * paw.palm_x + 0.65 * tx
        paw.palm_y = 0.35 * paw.palm_y + 0.65 * ty
        paw.raised = False
        paw.slap_timer = 0.13
        paw.hover_timer = 0.55

        # Whole-body cute puppy bounce & subtle lean toward slapping side
        self._slap_dip = 3.2
        self.target_lean_deg = -2.4 if paw_side == "left" else 2.4

        # Cock the OTHER paw up slightly during fast alternating Rush slaps so you see paw pads!
        other_paw = self.right_paw if paw_side == "left" else self.left_paw
        mouse_busy = (self.time - self.last_mouse_time) < 1.1 or self.mouse_left_down or self.mouse_right_down
        other_side = "right" if paw_side == "left" else "left"
        if not (mouse_busy and other_side == self.layout.mouse_side):
            if other_paw.slap_timer <= 0.02 and self.rush_level >= 0.35:
                other_paw.hover_timer = max(other_paw.hover_timer, 0.32)

        if self.config.show_bubbles:
            self._spawn_bubble(bubble_label, spec.cx, spec.cy - 12.0)

    def _handle_mouse_event(self, ev: MouseInputEvent) -> None:
        self.last_mouse_time = self.time
        clicked = False
        if ev.left_down is not None:
            if ev.left_down and not self.mouse_left_down:
                clicked = True
            self.mouse_left_down = ev.left_down
        if ev.right_down is not None:
            if ev.right_down and not self.mouse_right_down:
                clicked = True
            self.mouse_right_down = ev.right_down
        if ev.middle_down is not None:
            if ev.middle_down and not self.mouse_middle_down:
                clicked = True
            self.mouse_middle_down = ev.middle_down
        if ev.wheel_delta:
            self.wheel_pulse = 1.0
            self.wheel_dir = 1 if ev.wheel_delta > 0 else -1

        if clicked:
            ms_side = self.layout.mouse_side
            ms_paw = self.left_paw if ms_side == "left" else self.right_paw
            mx, my = self.current_mouse_center()
            tx, ty = self._clamp_short_paw_target(ms_side, mx, my - 8.0)
            ms_paw.target_x, ms_paw.target_y = tx, ty
            ms_paw.raised = False
            ms_paw.slap_timer = 0.13
            ms_paw.hover_timer = 0.35
            self._slap_dip = 2.6
            self.target_lean_deg = -2.0 if ms_side == "left" else 2.0

    def _spawn_bubble(self, label: str, x: float, y: float) -> None:
        spawn_x = _clamp(x, 24.0, BASE_WIDTH - 24.0)
        for existing in reversed(self.bubbles[-4:]):
            if existing.age < 0.22 and abs(existing.x - spawn_x) < 28.0:
                offset = 16.0 if spawn_x <= existing.x else -16.0
                spawn_x = _clamp(spawn_x + offset, 24.0, BASE_WIDTH - 24.0)
                break
        self.bubbles.append(KeyBubble(label=label, x=spawn_x, y=y))
        if len(self.bubbles) > 14:
            self.bubbles = self.bubbles[-14:]

    def update_cursor(
        self,
        screen_nx: float,
        screen_ny: float,
        local_x: float | None = None,
        local_y: float | None = None,
        dt: float = 1 / 60.0,
    ) -> None:
        nx = _clamp(screen_nx, 0.0, 1.0)
        ny = _clamp(screen_ny, 0.0, 1.0)
        if self._last_screen_cursor is not None:
            psx, psy = self._last_screen_cursor
            if math.hypot(nx - psx, ny - psy) > 0.0025:
                self.last_mouse_time = self.time
        self._last_screen_cursor = (nx, ny)

        self.mouse_nx = nx
        self.mouse_ny = ny
        self.target_look_x = (self.mouse_nx - 0.5) * 2.0
        self.target_look_y = (self.mouse_ny - 0.5) * 2.0

        if local_x is not None and local_y is not None:
            dx_n = (local_x - self.rig.pet_head_cx) / self.rig.pet_rx
            dy_n = (local_y - self.rig.pet_head_cy) / self.rig.pet_ry
            in_head = (dx_n * dx_n + dy_n * dy_n) <= 1.0
            if self._last_local_cursor is not None and in_head:
                px, py = self._last_local_cursor
                move_dist = math.hypot(local_x - px, local_y - py)
                if 1.5 <= move_dist <= 55.0:
                    self.pet_energy = _clamp(self.pet_energy + move_dist * 0.015, 0.0, 1.0)
            self._last_local_cursor = (local_x, local_y)
        else:
            self._last_local_cursor = None

    def step(self, dt: float) -> None:
        dt = _clamp(dt, 0.001, 0.05)
        self.time += dt

        while self._key_times_rush and (self.time - self._key_times_rush[0]) > 2.2:
            self._key_times_rush.popleft()
        while self._key_times_apm and (self.time - self._key_times_apm[0]) > 6.0:
            self._key_times_apm.popleft()

        raw_apm = len(self._key_times_apm) * 10.0
        self.apm = _approach(self.apm, raw_apm, 6.0 if raw_apm > self.apm else 2.4, dt)

        keys_per_sec = len(self._key_times_rush) / 2.2
        target_rush = _clamp((keys_per_sec - 2.0) / 3.8, 0.0, 1.0)
        self.rush_level = _approach(self.rush_level, target_rush, 5.5 if target_rush > self.rush_level else 1.8, dt)

        self.eye_look_x = _approach(self.eye_look_x, self.target_look_x, 12.0, dt)
        self.eye_look_y = _approach(self.eye_look_y, self.target_look_y, 12.0, dt)
        self.smooth_mouse_nx = _approach(self.smooth_mouse_nx, self.mouse_nx, 16.0, dt)
        self.smooth_mouse_ny = _approach(self.smooth_mouse_ny, self.mouse_ny, 16.0, dt)

        for code in list(self.key_press_glow.keys()):
            if code in self.pressed_keys:
                self.key_press_glow[code] = 1.0
            else:
                self.key_press_glow[code] -= dt * 6.5
                if self.key_press_glow[code] <= 0.0:
                    del self.key_press_glow[code]

        self.wheel_pulse = max(0.0, self.wheel_pulse - dt * 5.0)
        self.pet_energy = max(0.0, self.pet_energy - dt * 0.72)
        self._slap_dip = max(0.0, self._slap_dip - dt * 22.0)

        # Update short paws: slap down -> lift showing paw pads -> settle to rest
        mouse_side = self.layout.mouse_side
        mouse_active = (
            (self.time - self.last_mouse_time) < 1.8
            or self.mouse_left_down
            or self.mouse_right_down
        )

        for side in ("left", "right"):
            paw = self.left_paw if side == "left" else self.right_paw
            rx, ry = self._rest_palm_pos(side)

            if paw.slap_timer > 0.0:
                paw.slap_timer = max(0.0, paw.slap_timer - dt)
                paw.raised = False
            elif side == mouse_side and mouse_active:
                tx, ty = self._clamp_short_paw_target(side, rx, ry)
                paw.target_x, paw.target_y = tx, ty
                paw.raised = False
                paw.hover_timer = max(0.0, paw.hover_timer - dt)
            elif paw.hover_timer > 0.0:
                paw.hover_timer = max(0.0, paw.hover_timer - dt)
                paw.raised = True
                tx, ty = self._clamp_short_paw_target(side, rx, ry - 8.0)
                paw.target_x, paw.target_y = tx, ty
            else:
                tx, ty = self._clamp_short_paw_target(side, rx, ry)
                paw.target_x, paw.target_y = tx, ty
                paw.raised = False

            paw_speed = 26.0 + self.rush_level * 14.0
            paw.palm_x = _approach(paw.palm_x, paw.target_x, paw_speed, dt)
            paw.palm_y = _approach(paw.palm_y, paw.target_y, paw_speed, dt)

        # Return body lean gently to upright when idle
        if (self.time - self.last_key_time) > 0.25 and (self.time - self.last_mouse_time) > 0.25:
            self.target_lean_deg = 0.0
        self.body_lean_deg = _approach(self.body_lean_deg, self.target_lean_deg, 14.0, dt)

        # Breathing + slap dip + rush bounce (softer lounge breathing when snacking in beanbag)
        breath_amp = 0.85 if self.idle_snacking else 1.2
        breath = math.sin(self.time * (2.1 if self.idle_snacking else 2.5)) * breath_amp
        rush_bounce = abs(math.sin(self.time * 18.0)) * (2.2 * self.rush_level)
        self.body_bob = breath + self._slap_dip + rush_bounce

        # Occasional happy '^ ^' smile during relaxed idle (classic skin)
        idle_secs = min(self.time - self.last_key_time, self.time - self.last_mouse_time)
        self.idle_smile = idle_secs > 4.0 and math.sin(self.time * 0.55) > 0.45

        # Blinking
        if self.time >= self._next_blink_at:
            self._blink_timer = 0.14
            self._next_blink_at = self.time + self._rng.uniform(2.6, 4.8)
        if self._blink_timer > 0.0:
            self._blink_timer = max(0.0, self._blink_timer - dt)
            self.blink_amount = math.sin((1.0 - self._blink_timer / 0.14) * math.pi)
        else:
            self.blink_amount = 0.0

        wag_freq = 2.8 + self.rush_level * 12.0 + (5.0 if self.pet_energy > 0.25 else 0.0)
        self.tail_phase += dt * wag_freq

        if self.pet_energy > 0.25:
            self._heart_cooldown -= dt
            if self._heart_cooldown <= 0.0:
                self._heart_cooldown = 0.26
                heart_top_y = max(22.0, self.rig.pet_head_cy - 44.0)
                self.hearts.append(
                    FloatingHeart(
                        x=self.rig.pet_head_cx + self._rng.uniform(-30.0, 30.0),
                        y=heart_top_y + self._rng.uniform(-6.0, 8.0),
                        vx=self._rng.uniform(-10.0, 10.0),
                        vy=-30.0 - self._rng.uniform(0.0, 10.0),
                        scale=self._rng.uniform(0.8, 1.15),
                    )
                )
        else:
            self._heart_cooldown = 0.05

        if self.rush_level > 0.55:
            self._sweat_cooldown -= dt
            if self._sweat_cooldown <= 0.0:
                self._sweat_cooldown = 0.26 - 0.08 * self.rush_level
                side_dir = -1.0 if self._rng.random() < 0.5 else 1.0
                self.sweats.append(
                    SweatDrop(
                        x=self.rig.pet_head_cx + side_dir * self._rng.uniform(self.rig.pet_rx * 0.78, self.rig.pet_rx * 0.96),
                        y=self.rig.pet_head_cy - 8.0 + self._rng.uniform(-10.0, 8.0),
                        vx=side_dir * self._rng.uniform(14.0, 24.0),
                        vy=-16.0 + self._rng.uniform(-5.0, 6.0),
                        scale=self._rng.uniform(0.9, 1.2),
                    )
                )
        else:
            self._sweat_cooldown = 0.08

        for b in self.bubbles:
            b.age += dt
            b.y -= 30.0 * dt
        self.bubbles = [b for b in self.bubbles if b.age < b.duration]

        for h in self.hearts:
            h.age += dt
            h.x += h.vx * dt
            h.y += h.vy * dt
        self.hearts = [h for h in self.hearts if h.age < h.duration]

        for s in self.sweats:
            s.age += dt
            s.x += s.vx * dt
            s.y += s.vy * dt
            s.vy += 65.0 * dt
        self.sweats = [s for s in self.sweats if s.age < s.duration]
