"""Centered Shiba desk composition and extensible SKIN_REGISTRY (built-in + skins/<id>/skin.json packs) for ShibaKey V2."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
import json
from pathlib import Path
from typing import Any

from core.paths import get_bundled_skins_dir, get_user_skins_dir, is_frozen

BASE_WIDTH = 410.0
BASE_HEIGHT = 330.0

# Classic Shiba sprite placement (cropped from 1080x1920 box [70..985, 415..1585] -> 915x1170)
SHIBA_X = 86.0
SHIBA_Y = 8.0
SHIBA_W = 208.0
SHIBA_H = 266.0
_ORIG_SCALE = SHIBA_W / 915.0

# Classic anatomical anchors on canvas
TAIL_PIVOT_X = SHIBA_X + (208.0 - 70.0) * _ORIG_SCALE  # ~117.4
TAIL_PIVOT_Y = SHIBA_Y + (1375.0 - 415.0) * _ORIG_SCALE  # ~226.2

LEFT_EYE_X = SHIBA_X + (502.0 - 70.0) * _ORIG_SCALE  # ~184.2
LEFT_EYE_Y = SHIBA_Y + (776.0 - 415.0) * _ORIG_SCALE  # ~90.1
RIGHT_EYE_X = SHIBA_X + (734.0 - 70.0) * _ORIG_SCALE  # ~236.9
RIGHT_EYE_Y = SHIBA_Y + (728.0 - 415.0) * _ORIG_SCALE  # ~79.2
HEAD_NATURAL_TILT_DEG = -11.45

PET_HEAD_CX = SHIBA_X + (615.0 - 70.0) * _ORIG_SCALE  # ~209.9
PET_HEAD_CY = SHIBA_Y + (760.0 - 415.0) * _ORIG_SCALE  # ~86.4

LEFT_WRIST_X = SHIBA_X + (468.0 - 70.0) * _ORIG_SCALE  # ~176.5
LEFT_WRIST_Y = SHIBA_Y + (1368.0 - 415.0) * _ORIG_SCALE  # ~224.6
RIGHT_WRIST_X = SHIBA_X + (752.0 - 70.0) * _ORIG_SCALE  # ~241.0
RIGHT_WRIST_Y = SHIBA_Y + (1362.0 - 415.0) * _ORIG_SCALE  # ~223.3

SKINS_DIR = get_user_skins_dir()
DEFAULT_SKIN_ID = "classic_red"
REQUIRED_SKIN_ASSETS = ("body_happy", "body_eyeless", "paw_down", "paw_up")
_VALID_COATS = ("red", "black", "white")


@dataclass(frozen=True)
class SkinDescriptor:
    """Declarative skin definition in SKIN_REGISTRY supporting hot-swappable character skins."""

    id: str
    config_skin: str
    coat: str
    label: str
    family: str  # "classic" (built-in) | "custom" (skins/<id>/skin.json)
    body_happy_asset: str
    body_eyeless_asset: str
    paw_down_asset: str
    paw_up_asset: str
    body_normal_asset: str | None = None
    body_snack_asset: str | None = None
    tail_asset: str | None = None
    shoulder_overlay_asset: str | None = None
    eye_mode: str = "classic"  # "classic" | "anime"
    arm_mode: str = "paw"  # "paw" (short paws) | "sleeve_arm" (continuous articulated anime sleeve arm)
    arm_style: dict[str, Any] = field(default_factory=dict, compare=False)
    ink_color: str = "#18120E"
    mousepad_color: str = "#8B6B55"
    mousepad_trim_color: str = "#F3E3D0"
    keyboard_theme: str = "classic"
    supports_idle_snack: bool = False
    tray_crop_box: tuple[float, float, float, float] = (0.14, 0.0, 0.78, 0.56)
    assets_dir: str | None = None  # None -> shared shiba_pet_v2/assets, else the skin pack folder
    rig_overrides: dict[str, Any] = field(default_factory=dict, compare=False)
    builtin: bool = True


def _builtin_classic(coat: str, label: str) -> SkinDescriptor:
    return SkinDescriptor(
        id=f"classic_{coat}",
        config_skin="classic",
        coat=coat,
        label=label,
        family="classic",
        body_happy_asset=f"body_happy_{coat}.png",
        body_eyeless_asset=f"body_eyeless_{coat}.png",
        paw_down_asset=f"paw_down_{coat}.png",
        paw_up_asset=f"paw_up_{coat}.png",
        tail_asset=f"tail_{coat}.png",
    )


_BUILTIN_SKINS: tuple[SkinDescriptor, ...] = (
    _builtin_classic("red", "经典三角巾柴 · 赤柴"),
    _builtin_classic("black", "经典三角巾柴 · 黑柴"),
    _builtin_classic("white", "经典三角巾柴 · 白柴"),
)

SKIN_REGISTRY: dict[str, SkinDescriptor] = {d.id: d for d in _BUILTIN_SKINS}


def register_skin(descriptor: SkinDescriptor) -> None:
    """Register a custom character skin at runtime into SKIN_REGISTRY."""
    SKIN_REGISTRY[descriptor.id] = descriptor


def _parse_skin_pack(pack_dir: Path) -> SkinDescriptor | None:
    """Parse skins/<id>/skin.json; return None when the pack is missing/invalid/incomplete."""
    try:
        raw = json.loads((pack_dir / "skin.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None

    skin_id = str(raw.get("id") or pack_dir.name).strip()
    if not skin_id or skin_id == "classic" or skin_id in {d.id for d in _BUILTIN_SKINS}:
        return None
    if Path(skin_id).name != skin_id:
        return None

    assets = raw.get("assets")
    assets = assets if isinstance(assets, dict) else {}

    def _asset(key: str, required: bool) -> str | None:
        name = assets.get(key, f"{key}.png" if required else None)
        if not isinstance(name, str) or not name or Path(name).name != name:
            return None
        return name if (pack_dir / name).is_file() else None

    required_files = {key: _asset(key, True) for key in REQUIRED_SKIN_ASSETS}
    if any(v is None for v in required_files.values()):
        return None
    if "body_normal" in assets:
        body_normal = _asset("body_normal", False)
    else:
        body_normal = "body_normal.png" if (pack_dir / "body_normal.png").is_file() else None
    tail = _asset("tail", False)
    snack = _asset("body_snack", False)
    if "shoulder_overlay" in assets:
        shoulder_overlay = _asset("shoulder_overlay", False)
    else:
        shoulder_overlay = "shoulder_overlay.png" if (pack_dir / "shoulder_overlay.png").is_file() else None

    coat = raw.get("coat") if raw.get("coat") in _VALID_COATS else "red"
    eye_mode = "anime" if raw.get("eye_mode") == "anime" else "classic"
    arm_mode = "sleeve_arm" if raw.get("arm_mode") == "sleeve_arm" else "paw"
    raw_arm_style = raw.get("arm_style")
    arm_style = dict(raw_arm_style) if isinstance(raw_arm_style, dict) else {}
    mousepad_color = str(raw.get("mousepad_color") or "#8B6B55").strip() or "#8B6B55"
    mousepad_trim_color = str(raw.get("mousepad_trim_color") or "#F3E3D0").strip() or "#F3E3D0"
    keyboard_theme = str(raw.get("keyboard_theme") or "classic").strip().lower() or "classic"
    crop = raw.get("tray_crop_box")
    tray_crop = (0.14, 0.0, 0.78, 0.56)
    if isinstance(crop, (list, tuple)) and len(crop) == 4 and all(isinstance(v, (int, float)) for v in crop):
        tray_crop = tuple(float(v) for v in crop)  # type: ignore[assignment]
    rig = raw.get("rig")
    return SkinDescriptor(
        id=skin_id,
        config_skin=skin_id,
        coat=coat,
        label=str(raw.get("label") or skin_id),
        family="custom",
        body_happy_asset=required_files["body_happy"] or "",
        body_eyeless_asset=required_files["body_eyeless"] or "",
        paw_down_asset=required_files["paw_down"] or "",
        paw_up_asset=required_files["paw_up"] or "",
        body_normal_asset=body_normal,
        body_snack_asset=snack,
        tail_asset=tail,
        shoulder_overlay_asset=shoulder_overlay,
        eye_mode=eye_mode,
        arm_mode=arm_mode,
        arm_style=arm_style,
        ink_color=str(raw.get("ink_color") or "#18120E"),
        mousepad_color=mousepad_color,
        mousepad_trim_color=mousepad_trim_color,
        keyboard_theme=keyboard_theme,
        supports_idle_snack=bool(raw.get("idle_snack", snack is not None)) and snack is not None,
        tray_crop_box=tray_crop,
        assets_dir=str(pack_dir),
        rig_overrides=dict(rig) if isinstance(rig, dict) else {},
        builtin=False,
    )


def _scan_skins_root(root: Path) -> list[SkinDescriptor]:
    found: list[SkinDescriptor] = []
    if not root.is_dir():
        return found
    for pack_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        desc = _parse_skin_pack(pack_dir)
        if desc is not None and desc.id not in {d.id for d in found}:
            found.append(desc)
    return found


def discover_custom_skins(skins_dir: Path | None = None) -> list[SkinDescriptor]:
    """Scan skins/<skin_id>/skin.json packs (bundled + external user skins when frozen)."""
    if skins_dir is not None:
        return _scan_skins_root(Path(skins_dir))

    merged: dict[str, SkinDescriptor] = {}
    if is_frozen():
        bundled = get_bundled_skins_dir()
        for desc in _scan_skins_root(bundled):
            merged[desc.id] = desc
    for desc in _scan_skins_root(SKINS_DIR):
        merged[desc.id] = desc  # External user packs next to EXE extend or override bundled ones
    return list(merged.values())


def refresh_skins(skins_dir: Path | None = None) -> list[str]:
    """Re-scan the skins folder: drop previously loaded custom packs, register current ones."""
    for sid in [sid for sid, d in SKIN_REGISTRY.items() if not d.builtin]:
        del SKIN_REGISTRY[sid]
    ids: list[str] = []
    for desc in discover_custom_skins(skins_dir):
        register_skin(desc)
        ids.append(desc.id)
    return ids


refresh_skins()


def resolve_skin_descriptor(skin: str = DEFAULT_SKIN_ID, coat: str = "red") -> SkinDescriptor:
    """Resolve (skin, coat) from ShibaV2Config to its active SkinDescriptor."""
    if skin == "classic":
        safe_coat = coat if coat in _VALID_COATS else "red"
        return SKIN_REGISTRY[f"classic_{safe_coat}"]
    if skin in SKIN_REGISTRY:
        return SKIN_REGISTRY[skin]
    return SKIN_REGISTRY[DEFAULT_SKIN_ID]


@dataclass(frozen=True)
class SkinRig:
    """Per-skin sprite bounds and anatomical anchors mapped onto the 410x330 logical canvas."""

    skin: str
    descriptor_id: str
    shiba_x: float
    shiba_y: float
    shiba_w: float
    shiba_h: float
    pivot_x: float
    pivot_y: float
    left_eye_x: float
    left_eye_y: float
    right_eye_x: float
    right_eye_y: float
    head_tilt_deg: float
    pet_head_cx: float
    pet_head_cy: float
    pet_rx: float
    pet_ry: float
    left_wrist_x: float
    left_wrist_y: float
    right_wrist_x: float
    right_wrist_y: float
    left_shoulder_x: float
    left_shoulder_y: float
    right_shoulder_x: float
    right_shoulder_y: float
    tail_pivot_x: float
    tail_pivot_y: float
    has_separate_tail: bool
    supports_idle_snack: bool
    ink_color: str
    eye_scale: float
    paw_scale: float


# skin.json "rig" shortcuts: name -> (x field, y field)
_RIG_POINT_KEYS = {
    "left_eye": ("left_eye_x", "left_eye_y"),
    "right_eye": ("right_eye_x", "right_eye_y"),
    "left_wrist": ("left_wrist_x", "left_wrist_y"),
    "right_wrist": ("right_wrist_x", "right_wrist_y"),
    "left_shoulder": ("left_shoulder_x", "left_shoulder_y"),
    "right_shoulder": ("right_shoulder_x", "right_shoulder_y"),
    "pet_head": ("pet_head_cx", "pet_head_cy"),
    "pivot": ("pivot_x", "pivot_y"),
    "tail_pivot": ("tail_pivot_x", "tail_pivot_y"),
}
_RIG_NUMERIC_FIELDS = {
    f.name for f in fields(SkinRig) if f.type in ("float", float) and f.name not in {"skin"}
}


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _apply_rig_overrides(rig: SkinRig, overrides: dict[str, Any]) -> SkinRig:
    changes: dict[str, float] = {}
    for key, value in overrides.items():
        if key in _RIG_POINT_KEYS and isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_num(v) for v in value):
            xk, yk = _RIG_POINT_KEYS[key]
            changes[xk], changes[yk] = float(value[0]), float(value[1])
        elif key in _RIG_NUMERIC_FIELDS and _is_num(value):
            changes[key] = float(value)
    return replace(rig, **changes) if changes else rig


def get_skin_rig(skin: str = DEFAULT_SKIN_ID, coat: str = "red") -> SkinRig:
    """Return anatomical canvas rig for any registered skin (custom packs may override via skin.json 'rig')."""
    desc = resolve_skin_descriptor(skin, coat)
    rig = SkinRig(
        skin="classic" if desc.builtin else desc.config_skin,
        descriptor_id=desc.id,
        shiba_x=SHIBA_X,
        shiba_y=SHIBA_Y,
        shiba_w=SHIBA_W,
        shiba_h=SHIBA_H,
        pivot_x=209.0,
        pivot_y=248.0,
        left_eye_x=LEFT_EYE_X,
        left_eye_y=LEFT_EYE_Y,
        right_eye_x=RIGHT_EYE_X,
        right_eye_y=RIGHT_EYE_Y,
        head_tilt_deg=HEAD_NATURAL_TILT_DEG,
        pet_head_cx=PET_HEAD_CX,
        pet_head_cy=PET_HEAD_CY,
        pet_rx=68.0,
        pet_ry=58.0,
        left_wrist_x=LEFT_WRIST_X,
        left_wrist_y=LEFT_WRIST_Y,
        right_wrist_x=RIGHT_WRIST_X,
        right_wrist_y=RIGHT_WRIST_Y,
        left_shoulder_x=LEFT_WRIST_X,
        left_shoulder_y=LEFT_WRIST_Y - 22.0,
        right_shoulder_x=RIGHT_WRIST_X,
        right_shoulder_y=RIGHT_WRIST_Y - 22.0,
        tail_pivot_x=TAIL_PIVOT_X,
        tail_pivot_y=TAIL_PIVOT_Y,
        has_separate_tail=desc.tail_asset is not None,
        supports_idle_snack=desc.supports_idle_snack,
        ink_color=desc.ink_color,
        eye_scale=1.0,
        paw_scale=1.0,
    )
    return _apply_rig_overrides(rig, desc.rig_overrides)



@dataclass(frozen=True)
class KeyCapSpec:
    code: str
    label: str
    row: int
    u_x: float
    u_w: float
    hand: str
    accent: str
    cx: float
    cy: float
    top_w: float
    bot_w: float
    h: float


@dataclass(frozen=True)
class DeskLayoutV2:
    """Layout with Shiba seated in the middle, mouse under Shiba's chosen hand, keyboard under the other."""

    mouse_hand: str  # "right" = Shiba's right hand (viewer's left) | "left" = Shiba's left hand (viewer's right)
    mouse_side: str  # Viewer canvas side where mouse sits: "left" when mouse_hand=="right", else "right"
    kb_center_x: float
    kb_top_y: float
    kb_bottom_y: float
    kb_top_w: float
    kb_bot_w: float
    mouse_base_cx: float
    mouse_base_cy: float
    keys: dict[str, KeyCapSpec]
    ordered_keys: tuple[KeyCapSpec, ...]


_KEYBOARD_ROWS: tuple[tuple[tuple[str, str, float, str, str], ...], ...] = (
    (
        ("ESC", "Esc", 1.0, "left", "warm"),
        ("1", "1", 1.0, "left", "alpha"),
        ("2", "2", 1.0, "left", "alpha"),
        ("3", "3", 1.0, "left", "alpha"),
        ("4", "4", 1.0, "left", "alpha"),
        ("5", "5", 1.0, "left", "alpha"),
        ("6", "6", 1.0, "left", "alpha"),
        ("7", "7", 1.0, "right", "alpha"),
        ("8", "8", 1.0, "right", "alpha"),
        ("9", "9", 1.0, "right", "alpha"),
        ("0", "0", 1.0, "right", "alpha"),
        ("MINUS", "-", 1.0, "right", "alpha"),
        ("EQUAL", "=", 1.0, "right", "alpha"),
        ("BACK", "Bksp", 2.0, "right", "mod"),
    ),
    (
        ("TAB", "Tab", 1.5, "left", "mod"),
        ("Q", "Q", 1.0, "left", "alpha"),
        ("W", "W", 1.0, "left", "alpha"),
        ("E", "E", 1.0, "left", "alpha"),
        ("R", "R", 1.0, "left", "alpha"),
        ("T", "T", 1.0, "left", "alpha"),
        ("Y", "Y", 1.0, "right", "alpha"),
        ("U", "U", 1.0, "right", "alpha"),
        ("I", "I", 1.0, "right", "alpha"),
        ("O", "O", 1.0, "right", "alpha"),
        ("P", "P", 1.0, "right", "alpha"),
        ("LBRACKET", "[", 1.0, "right", "alpha"),
        ("RBRACKET", "]", 1.0, "right", "alpha"),
        ("BACKSLASH", "\\", 1.5, "right", "mod"),
    ),
    (
        ("CAPS", "Caps", 1.75, "left", "mod"),
        ("A", "A", 1.0, "left", "alpha"),
        ("S", "S", 1.0, "left", "alpha"),
        ("D", "D", 1.0, "left", "alpha"),
        ("F", "F", 1.0, "left", "alpha"),
        ("G", "G", 1.0, "left", "alpha"),
        ("H", "H", 1.0, "right", "alpha"),
        ("J", "J", 1.0, "right", "alpha"),
        ("K", "K", 1.0, "right", "alpha"),
        ("L", "L", 1.0, "right", "alpha"),
        ("SEMICOLON", ";", 1.0, "right", "alpha"),
        ("QUOTE", "'", 1.0, "right", "alpha"),
        ("ENTER", "Enter", 2.25, "right", "warm"),
    ),
    (
        ("LSHIFT", "Shift", 2.0, "left", "mod"),
        ("Z", "Z", 1.0, "left", "alpha"),
        ("X", "X", 1.0, "left", "alpha"),
        ("C", "C", 1.0, "left", "alpha"),
        ("V", "V", 1.0, "left", "alpha"),
        ("B", "B", 1.0, "left", "alpha"),
        ("N", "N", 1.0, "right", "alpha"),
        ("M", "M", 1.0, "right", "alpha"),
        ("COMMA", ",", 1.0, "right", "alpha"),
        ("PERIOD", ".", 1.0, "right", "alpha"),
        ("SLASH", "/", 1.0, "right", "alpha"),
        ("RSHIFT", "Shift", 1.0, "right", "mod"),
        ("UP", "↑", 1.0, "right", "warm"),
        ("DELETE", "Del", 1.0, "right", "mod"),
    ),
    (
        ("LCTRL", "Ctrl", 1.25, "left", "mod"),
        ("LWIN", "Win", 1.1, "left", "mod"),
        ("LALT", "Alt", 1.15, "left", "mod"),
        ("SPACE", "Space", 6.25, "left", "warm"),
        ("RALT", "Alt", 1.1, "right", "mod"),
        ("RCTRL", "Ctrl", 1.15, "right", "mod"),
        ("LEFT", "←", 1.0, "right", "warm"),
        ("DOWN", "↓", 1.0, "right", "warm"),
        ("RIGHT", "→", 1.0, "right", "warm"),
    ),
)

KEY_FALLBACK_MAP: dict[str, tuple[str, str]] = {
    "GRAVE": ("ESC", "`"),
    "RWIN": ("RALT", "Win"),
    "APPS": ("RCTRL", "Menu"),
    "INSERT": ("DELETE", "Ins"),
    "HOME": ("DELETE", "Home"),
    "END": ("DELETE", "End"),
    "PGUP": ("UP", "PgUp"),
    "PGDN": ("DOWN", "PgDn"),
    "PRINTSCREEN": ("BACK", "PrtSc"),
    "SCROLL": ("BACK", "ScrLk"),
    "PAUSE": ("BACK", "Pause"),
    "NUMLOCK": ("BACK", "Num"),
    "NUM0": ("0", "Num0"),
    "NUM1": ("1", "Num1"),
    "NUM2": ("2", "Num2"),
    "NUM3": ("3", "Num3"),
    "NUM4": ("4", "Num4"),
    "NUM5": ("5", "Num5"),
    "NUM6": ("6", "Num6"),
    "NUM7": ("7", "Num7"),
    "NUM8": ("8", "Num8"),
    "NUM9": ("9", "Num9"),
    "NUM_ADD": ("EQUAL", "Num+"),
    "NUM_SUB": ("MINUS", "Num-"),
    "NUM_MUL": ("8", "Num*"),
    "NUM_DIV": ("SLASH", "Num/"),
    "NUM_DOT": ("PERIOD", "Num."),
    "F1": ("1", "F1"),
    "F2": ("2", "F2"),
    "F3": ("3", "F3"),
    "F4": ("4", "F4"),
    "F5": ("5", "F5"),
    "F6": ("6", "F6"),
    "F7": ("7", "F7"),
    "F8": ("8", "F8"),
    "F9": ("9", "F9"),
    "F10": ("0", "F10"),
    "F11": ("MINUS", "F11"),
    "F12": ("EQUAL", "F12"),
}


def build_desk_layout(mouse_hand: str = "right") -> DeskLayoutV2:
    """Build centered Shiba desk layout from Shiba's anatomical mouse_hand ('right' -> mouse on viewer's left)."""
    hand = "left" if mouse_hand == "left" else "right"
    # Shiba faces the viewer: Shiba's right hand is on the viewer's left side of the canvas!
    viewer_mouse_side = "left" if hand == "right" else "right"

    if viewer_mouse_side == "left":
        mouse_base_cx = 138.0
        kb_center_x = 298.0
    else:
        kb_center_x = 114.0
        mouse_base_cx = 276.0

    kb_top_y = 252.0
    kb_bottom_y = 310.0
    kb_top_w = 170.0
    kb_bot_w = 186.0
    mouse_base_cy = 278.0

    row_fractions = (0.0, 0.18, 0.37, 0.57, 0.78, 1.0)
    total_units = 15.0
    pad_x = 4.5
    pad_y = 3.2

    inner_top_y = kb_top_y + pad_y
    inner_bot_y = kb_bottom_y - pad_y
    inner_h = inner_bot_y - inner_top_y

    keys: dict[str, KeyCapSpec] = {}
    ordered: list[KeyCapSpec] = []

    # Rotate the entire keyboard 180° so it faces the character seated across the desk:
    # - Top row (row_idx=0, closest to character): Spacebar, modifiers, arrow keys
    # - Bottom row (row_idx=4, closest to viewer): Bksp (left) ... 3 2 1 Esc (right)
    # - Character's left-hand keys (Esc/Tab/QWER/ASDF) sit on viewer's RIGHT under the character's left hand.
    for row_idx, row_items in enumerate(reversed(_KEYBOARD_ROWS)):
        f0 = row_fractions[row_idx]
        f1 = row_fractions[row_idx + 1]
        gap_f = 0.016
        rf0 = f0 + gap_f * 0.5
        rf1 = f1 - gap_f * 0.5
        y0 = inner_top_y + rf0 * inner_h
        y1 = inner_top_y + rf1 * inner_h
        cy = 0.5 * (y0 + y1)
        h = y1 - y0

        w_at_y0 = (kb_top_w - 2 * pad_x) * (1.0 - rf0) + (kb_bot_w - 2 * pad_x) * rf0
        w_at_y1 = (kb_top_w - 2 * pad_x) * (1.0 - rf1) + (kb_bot_w - 2 * pad_x) * rf1

        u_cursor = 0.0
        for code, label, u_w, hand_tag, accent in reversed(row_items):
            u_left = u_cursor + 0.06
            u_right = u_cursor + u_w - 0.06
            frac_l = u_left / total_units - 0.5
            frac_r = u_right / total_units - 0.5

            x0_l = kb_center_x + frac_l * w_at_y0
            x0_r = kb_center_x + frac_r * w_at_y0
            x1_l = kb_center_x + frac_l * w_at_y1
            x1_r = kb_center_x + frac_r * w_at_y1

            spec = KeyCapSpec(
                code=code,
                label=label,
                row=row_idx,
                u_x=u_cursor + u_w * 0.5,
                u_w=u_w,
                hand=hand_tag,
                accent=accent,
                cx=0.25 * (x0_l + x0_r + x1_l + x1_r),
                cy=cy,
                top_w=x0_r - x0_l,
                bot_w=x1_r - x1_l,
                h=h,
            )
            keys[code] = spec
            ordered.append(spec)
            u_cursor += u_w

    return DeskLayoutV2(
        mouse_hand=hand,
        mouse_side=viewer_mouse_side,
        kb_center_x=kb_center_x,
        kb_top_y=kb_top_y,
        kb_bottom_y=kb_bottom_y,
        kb_top_w=kb_top_w,
        kb_bot_w=kb_bot_w,
        mouse_base_cx=mouse_base_cx,
        mouse_base_cy=mouse_base_cy,
        keys=keys,
        ordered_keys=tuple(ordered),
    )


def resolve_key_target(layout: DeskLayoutV2, key_code: str) -> tuple[KeyCapSpec, str]:
    if key_code in layout.keys:
        spec = layout.keys[key_code]
        return spec, spec.label
    if key_code in KEY_FALLBACK_MAP:
        target_code, bubble_label = KEY_FALLBACK_MAP[key_code]
        return layout.keys[target_code], bubble_label
    return layout.keys["SPACE"], key_code.title()
