"""Configuration persistence and Windows autostart helpers for ShibaKey V2."""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    import winreg
else:  # pragma: no cover
    winreg = None  # type: ignore[assignment]


VALID_SKINS = ("classic", "classic_red", "classic_black", "classic_white")
DEFAULT_SKIN = "classic_red"
VALID_COATS = ("red", "black", "white")
VALID_MOUSE_HANDS = ("right", "left")
VALID_SCALES = (0.5, 0.75, 1.0, 1.25, 1.5)
VALID_OPACITIES = (0.6, 0.8, 1.0)

AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "ShibaKeyPetV2"


def _is_registered_skin(skin_id: str) -> bool:
    if skin_id in VALID_SKINS:
        return True
    try:
        from core.desk_layout import SKIN_REGISTRY

        return skin_id in SKIN_REGISTRY
    except Exception:
        return False


def get_default_config_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "ShibaKeyV2"
    return Path.home() / ".config" / "shiba_key_v2"


def get_default_config_path() -> Path:
    return get_default_config_dir() / "config.json"


@dataclass
class ShibaV2Config:
    """Persistent preferences for ShibaKey V2.

    Defaults:
    - skin="classic_red" (classic bandana Shiba; custom packs live in skins/<id>/skin.json)
    - mouse_hand="right" (Shiba's anatomical right hand holds the mouse -> mouse on viewer's left, keyboard on viewer's right)
    - show_apm=False (zero clutter)
    """

    skin: str = DEFAULT_SKIN
    coat: str = "red"
    mouse_hand: str = "right"
    click_through: bool = False
    show_bubbles: bool = True
    show_apm: bool = False
    always_on_top: bool = True
    autostart: bool = False
    scale: float = 1.0
    opacity: float = 1.0
    window_x: int | None = None
    window_y: int | None = None
    today_date: str = ""
    today_key_count: int = 0

    @property
    def viewer_mouse_side(self) -> str:
        """Canvas side where the mouse sits from the viewer's perspective ('left' when Shiba uses right hand)."""
        return "left" if self.mouse_hand == "right" else "right"

    def sanitized(self) -> "ShibaV2Config":
        skin = self.skin if _is_registered_skin(self.skin) else DEFAULT_SKIN
        coat = self.coat if self.coat in VALID_COATS else "red"
        if skin in ("classic_red", "classic_black", "classic_white"):
            coat = skin.split("_", 1)[1]
        mouse_hand = self.mouse_hand if self.mouse_hand in VALID_MOUSE_HANDS else "right"
        scale = min(VALID_SCALES, key=lambda v: abs(v - float(self.scale)))
        opacity = min(VALID_OPACITIES, key=lambda v: abs(v - float(self.opacity)))
        return ShibaV2Config(
            skin=skin,
            coat=coat,
            mouse_hand=mouse_hand,
            click_through=bool(self.click_through),
            show_bubbles=bool(self.show_bubbles),
            show_apm=bool(self.show_apm),
            always_on_top=bool(self.always_on_top),
            autostart=bool(self.autostart),
            scale=scale,
            opacity=opacity,
            window_x=int(self.window_x) if self.window_x is not None else None,
            window_y=int(self.window_y) if self.window_y is not None else None,
            today_date=str(self.today_date or ""),
            today_key_count=max(0, int(self.today_key_count)),
        )


def load_config(path: Path | None = None) -> ShibaV2Config:
    target = path or get_default_config_path()
    if not target.exists():
        return ShibaV2Config()
    try:
        raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return ShibaV2Config()
    if not isinstance(raw, dict):
        return ShibaV2Config()
    defaults = asdict(ShibaV2Config())
    merged = {k: raw.get(k, dv) for k, dv in defaults.items()}
    if "skin" not in raw and raw.get("coat") in VALID_COATS:
        merged["skin"] = "classic"  # legacy config: keep the saved coat colour
    try:
        return ShibaV2Config(**merged).sanitized()
    except (TypeError, ValueError):
        return ShibaV2Config()


def save_config(config: ShibaV2Config, path: Path | None = None) -> bool:
    """Atomically persist config with brief Windows file-lock retries; returns False on unrecoverable I/O error."""
    target = path or get_default_config_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    clean = config.sanitized()
    payload = json.dumps(asdict(clean), ensure_ascii=False, indent=2)
    tmp = target.with_name(f"{target.stem}.{os.getpid()}.tmp")
    for attempt in range(3):
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(target)
            return True
        except OSError:
            if attempt < 2:
                time.sleep(0.05)
    try:
        if tmp.exists():
            tmp.unlink()
    except OSError:
        pass
    try:
        target.write_text(payload, encoding="utf-8")
        return True
    except OSError:
        return False


def build_autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    python_exe = Path(sys.executable).resolve()
    pythonw_exe = python_exe.with_name("pythonw.exe")
    launcher_exe = pythonw_exe if pythonw_exe.exists() else python_exe
    entry_script = Path(__file__).resolve().parent.parent / "run.py"
    return f'"{launcher_exe}" "{entry_script}"'


def set_autostart(enabled: bool) -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, build_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def is_autostart_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return True
    except OSError:
        return False
