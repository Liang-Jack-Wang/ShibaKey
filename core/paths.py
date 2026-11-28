"""Pure-stdlib runtime path helpers for both source mode and PyInstaller frozen EXE mode."""

from __future__ import annotations

from pathlib import Path
import sys


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller frozen executable."""
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    """Directory containing bundled read-only assets (sys._MEIPASS when frozen, repo root in dev)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen() and meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def get_app_dir() -> Path:
    """Writable directory alongside the executable (or repo root in dev)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_assets_dir() -> Path:
    """Directory containing built-in classic Shiba sprites and application icon."""
    return get_bundle_dir() / "assets"


def get_bundled_skins_dir() -> Path:
    """Directory containing bundled skin packs shipped inside the EXE (or repo skins/ in dev)."""
    return get_bundle_dir() / "skins"


def get_user_skins_dir() -> Path:
    """Writable skins/ folder next to the EXE where users can drop custom skins/<id>/skin.json packs."""
    return get_app_dir() / "skins"
