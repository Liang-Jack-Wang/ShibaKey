"""Main launcher for ShibaKey V2 (supports source mode, frozen single-file EXE, and --smoke-test)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QImage, QPainter
from PySide6.QtWidgets import QApplication

from core.config import ShibaV2Config, load_config
from core.desk_layout import BASE_HEIGHT, BASE_WIDTH, SKIN_REGISTRY, refresh_skins
from core.paths import get_assets_dir, is_frozen
from core.pet_window import ShibaV2Window
from core.shiba_renderer import ShibaV2Renderer
from core.shiba_state import ShibaV2State

ERROR_ALREADY_EXISTS = 183


class _SingleInstanceMutex:
    def __init__(self, name: str = "Local\\ShibaKeyPet_V2_SingleInstance") -> None:
        self._name = name
        self._handle: int | None = None

    def acquire(self) -> bool:
        if sys.platform != "win32":
            return True
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, self._name)
        if not handle:
            return True
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if sys.platform == "win32" and self._handle:
            ctypes.windll.kernel32.CloseHandle(self._handle)
            self._handle = None


def _run_smoke_test(report_path: Path | None) -> int:
    """Headless self-check for verifying the frozen EXE loads & renders every bundled skin cleanly."""
    app = QApplication(sys.argv)
    refresh_skins()
    renderer = ShibaV2Renderer()

    results: dict[str, dict[str, object]] = {}
    all_ok = True
    for skin_id, desc in SKIN_REGISTRY.items():
        state = ShibaV2State(
            ShibaV2Config(skin=desc.config_skin, coat=desc.coat, show_apm=True, today_key_count=128),
            today_iso="2026-11-28",
        )
        state.apm = 42.0
        img = QImage(int(BASE_WIDTH), int(BASE_HEIGHT), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        renderer.render(p, state, scale=1.0, opacity=1.0)
        p.end()

        corner_tl = img.pixelColor(4, 4).alpha()
        body_sum = sum(img.pixelColor(x, y).alpha() for x in range(110, 300, 12) for y in range(70, 270, 12))
        ok = (corner_tl == 0) and (body_sum > 0)
        all_ok = all_ok and ok
        results[skin_id] = {
            "label": desc.label,
            "arm_mode": desc.arm_mode,
            "eye_mode": desc.eye_mode,
            "corner_tl_alpha": corner_tl,
            "body_alpha_sum": body_sum,
            "ok": ok,
        }

    payload = {
        "frozen": is_frozen(),
        "assets_dir": str(get_assets_dir()),
        "skin_count": len(SKIN_REGISTRY),
        "all_ok": all_ok,
        "skins": results,
    }
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    app.quit()
    return 0 if all_ok else 1


def main() -> int:
    if "--smoke-test" in sys.argv:
        report_path: Path | None = None
        idx = sys.argv.index("--smoke-test")
        if idx + 1 < len(sys.argv) and not sys.argv[idx + 1].startswith("-"):
            report_path = Path(sys.argv[idx + 1])
        return _run_smoke_test(report_path)

    mutex = _SingleInstanceMutex()
    if not mutex.acquire():
        return 0

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    icon_file = get_assets_dir() / "shiba_app.ico"
    if icon_file.is_file():
        app.setWindowIcon(QIcon(str(icon_file)))

    config = load_config()
    window = ShibaV2Window(config=config)
    window.show()

    try:
        return app.exec()
    finally:
        window.close()
        mutex.release()


if __name__ == "__main__":
    raise SystemExit(main())
