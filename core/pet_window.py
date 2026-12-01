"""True per-pixel transparent borderless floating window for ShibaKey V2."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import date
from pathlib import Path
import sys
import time

from PySide6.QtCore import QPoint, QUrl, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCursor, QDesktopServices, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from core import desk_layout
from core.config import (
    DEFAULT_SKIN,
    VALID_OPACITIES,
    VALID_SCALES,
    ShibaV2Config,
    is_autostart_enabled,
    save_config,
    set_autostart,
)
from core.desk_layout import BASE_HEIGHT, BASE_WIDTH, SKIN_REGISTRY, refresh_skins, resolve_skin_descriptor
from core.input_listener import RawInputListener
from core.paths import get_assets_dir, is_frozen
from core.shiba_renderer import ShibaV2Renderer
from core.shiba_state import ShibaV2State


GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

# Windows 11 DWM attributes to suppress any OS window border or drop-shadow box
DWMWA_NCRENDERING_POLICY = 2
DWMNCRP_DISABLED = 1
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1
DWMWA_BORDER_COLOR = 34
DWMWA_COLOR_NONE = 0xFFFFFFFE


MOUSE_HAND_CHOICES: tuple[tuple[str, str], ...] = (
    ("right", "柴犬右手拿鼠标（鼠标在左 · 键盘在右，默认）"),
    ("left", "柴犬左手拿鼠标（键盘在左 · 鼠标在右）"),
)


def clamp_window_position(
    x: int,
    y: int,
    w: int,
    h: int,
    screen_rects: list[tuple[int, int, int, int]],
    anchor_point: tuple[int, int] | None = None,
    scale: float = 1.0,
) -> tuple[int, int]:
    """Clamp window top-left (x, y) inside visible monitor work areas so it never sinks behind the taskbar or off-screen.

    Outer monitor edges (including the bottom taskbar edge) clamp tightly so the character & keyboard remain
    fully visible and grabbable, while shared multi-monitor seams remain open for smooth cross-screen dragging.
    """
    if not screen_rects:
        return (x, y)

    ax, ay = anchor_point if anchor_point is not None else (x + w // 2, y + h // 2)

    def _dist_sq(rect: tuple[int, int, int, int]) -> int:
        l, t, r, b = rect
        dx = 0 if l <= ax <= r else (l - ax if ax < l else ax - r)
        dy = 0 if t <= ay <= b else (t - ay if ay < t else ay - b)
        return dx * dx + dy * dy

    active = min(screen_rects, key=_dist_sq)
    l, t, r, b = active

    # Detect whether another monitor adjoins each edge so dragging across multi-monitor seams stays unrestricted
    has_left = any(
        o != active and o[2] <= l + 8 and o[3] > t and o[1] < b
        for o in screen_rects
    )
    has_right = any(
        o != active and o[0] >= r - 8 and o[3] > t and o[1] < b
        for o in screen_rects
    )
    has_top = any(
        o != active and o[3] <= t + 8 and o[2] > l and o[0] < r
        for o in screen_rects
    )
    has_bottom = any(
        o != active and o[1] >= b - 8 and o[2] > l and o[0] < r
        for o in screen_rects
    )

    # Allow only the slim transparent canvas margin to touch outer screen/taskbar edges
    pad_left = int(round(48 * scale))
    pad_right = int(round(18 * scale))
    pad_top = int(round(14 * scale))
    pad_bottom = int(round(14 * scale))

    min_x = l - pad_left
    max_x = r - w + 1 + pad_right
    min_y = t - pad_top
    max_y = b - h + 1 + pad_bottom

    if not has_left and not has_right:
        x = max(min_x, min(max_x, x)) if min_x <= max_x else min_x
    elif not has_left:
        x = max(min_x, x)
    elif not has_right:
        x = min(max_x, x)

    if not has_top and not has_bottom:
        y = max(min_y, min(max_y, y)) if min_y <= max_y else min_y
    elif not has_top:
        y = max(min_y, y)
    elif not has_bottom:
        y = min(max_y, y)

    return (x, y)


def create_v2_tray_icon(coat: str = "red", skin: str = DEFAULT_SKIN) -> QIcon:
    """Create system tray icon directly from the active SKIN_REGISTRY descriptor artwork."""
    assets_dir = get_assets_dir()
    desc = resolve_skin_descriptor(skin, coat)
    icon_asset = desc.body_snack_asset or desc.body_happy_asset
    base_dir = Path(desc.assets_dir) if desc.assets_dir else assets_dir
    img_path = base_dir / icon_asset
    if not img_path.exists() and desc.assets_dir is None and not is_frozen():
        from build_assets import build_all_assets

        build_all_assets(assets_dir)

    if not img_path.exists():
        fallback_path = assets_dir / "body_happy_red.png"
        if not fallback_path.exists() and not is_frozen():
            from build_assets import build_all_assets

            build_all_assets(assets_dir)
        img_path = fallback_path
        desc = resolve_skin_descriptor("classic", "red")

    src = QPixmap(str(img_path))
    if src.isNull():
        return QIcon()
    fx, fy, fw, fh = desc.tray_crop_box
    head_crop = src.copy(
        int(src.width() * fx),
        int(src.height() * fy),
        int(src.width() * fw),
        int(src.height() * fh),
    )
    icon_pix = head_crop.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return QIcon(icon_pix)


class ShibaV2Window(QWidget):
    """True per-pixel alpha floating pet window (never calls setWindowOpacity which breaks ULW!)."""

    def __init__(
        self,
        config: ShibaV2Config,
        config_path: Path | None = None,
        enable_input_listener: bool = True,
    ) -> None:
        super().__init__()
        self._config = config.sanitized()
        self._config_path = config_path

        # Never start silently locked in click-through mode across restarts (prevents users getting trapped un-draggable!)
        reset_stale_ct = self._config.click_through
        if reset_stale_ct:
            self._config.click_through = False

        if sys.platform == "win32":
            self._config.autostart = is_autostart_enabled()

        today_iso = date.today().isoformat()
        self._renderer = ShibaV2Renderer()
        self._state = ShibaV2State(self._config, today_iso=today_iso)
        self._state.ensure_today_date(today_iso)

        self._listener: RawInputListener | None = RawInputListener() if enable_input_listener else None
        self._drag_offset: QPoint | None = None
        self._last_tick = time.perf_counter()
        self._last_save_check = self._last_tick

        self._setup_window_flags()
        self._apply_geometry(initial=True)
        self._setup_tray()
        self._connect_screen_signals()

        if reset_stale_ct:
            self._persist_config()

        if self._listener is not None:
            try:
                self._listener.start()
            except Exception:
                pass

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(16)

    def _setup_window_flags(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        if self._config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        # IMPORTANT: Do NOT call setWindowOpacity() here! On Windows Qt6, setWindowOpacity()
        # switches HWND away from UpdateLayeredWindow per-pixel alpha and paints a solid window box!
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setWindowTitle("急柴 ShibaKey V2")

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_native_flags()

    def _apply_geometry(self, initial: bool = False) -> None:
        w = int(round(BASE_WIDTH * self._config.scale))
        h = int(round(BASE_HEIGHT * self._config.scale))
        self.setFixedSize(w, h)
        if initial and self._config.window_x is not None and self._config.window_y is not None:
            clamped = self._clamp_to_virtual_desktop(self._config.window_x, self._config.window_y, w, h)
            self.move(clamped)
            if clamped.x() != self._config.window_x or clamped.y() != self._config.window_y:
                self._config.window_x = clamped.x()
                self._config.window_y = clamped.y()
                self._persist_config()
        elif initial:
            self.reset_to_bottom_right(save=False)

    def _connect_screen_signals(self) -> None:
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.screenAdded.connect(self._on_screen_changed)
            app.screenRemoved.connect(self._on_screen_changed)
            app.primaryScreenChanged.connect(self._on_screen_changed)
            for scr in app.screens():
                scr.availableGeometryChanged.connect(self._on_screen_changed)

    def _on_screen_changed(self, *_args) -> None:
        pos = self.pos()
        clamped = self._clamp_to_virtual_desktop(pos.x(), pos.y(), self.width(), self.height())
        if clamped != pos:
            self.move(clamped)
            self._config.window_x = clamped.x()
            self._config.window_y = clamped.y()
            self._persist_config()

    def _clamp_to_virtual_desktop(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        anchor: QPoint | None = None,
    ) -> QPoint:
        screens = QGuiApplication.screens()
        if not screens:
            return QPoint(x, y)
        rects = []
        for scr in screens:
            g = scr.availableGeometry()
            rects.append((g.left(), g.top(), g.right(), g.bottom()))
        anchor_pt = (anchor.x(), anchor.y()) if anchor is not None else None
        cx, cy = clamp_window_position(x, y, w, h, rects, anchor_point=anchor_pt, scale=self._config.scale)
        return QPoint(cx, cy)

    def reset_to_bottom_right(self, save: bool = True) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - 14
        y = avail.bottom() - self.height() + 6
        self.move(x, y)
        self._config.window_x = x
        self._config.window_y = y
        if save:
            self._persist_config()

    def _apply_native_flags(self) -> None:
        """Suppress Windows 11 DWM frame/shadow and apply click-through / topmost cleanly."""
        if sys.platform != "win32" or not self.isVisible():
            return
        hwnd = int(self.winId())
        if not hwnd:
            return

        user32 = ctypes.windll.user32
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
        ]

        # Disable Windows 11 DWM border & shadow rectangle completely
        try:
            dwmapi = ctypes.windll.dwmapi
            dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
            dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
            nc_policy = ctypes.c_int(DWMNCRP_DISABLED)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_NCRENDERING_POLICY, ctypes.byref(nc_policy), ctypes.sizeof(nc_policy))
            corner_pref = ctypes.c_int(DWMWCP_DONOTROUND)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))
            border_none = ctypes.c_uint(DWMWA_COLOR_NONE)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border_none), ctypes.sizeof(border_none))
        except Exception:
            pass

        ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) | WS_EX_TOOLWINDOW
        if self._config.click_through:
            ex_style |= WS_EX_TRANSPARENT
        else:
            ex_style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex_style)

        insert_after = HWND_TOPMOST if self._config.always_on_top else HWND_NOTOPMOST
        user32.SetWindowPos(
            hwnd,
            insert_after,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )

    def _setup_tray(self) -> None:
        self._tray = QSystemTrayIcon(create_v2_tray_icon(self._config.coat, self._config.skin), self)
        self._update_tray_tooltip()
        self._menu = self._build_menu()
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _build_menu(self) -> QMenu:
        menu = QMenu(self)

        self._skin_menu = menu.addMenu("切换皮肤")
        self._skin_actions: dict[str, QAction] = {}
        self._populate_skin_menu()

        hand_menu = menu.addMenu("持鼠手设置")
        hand_group = QActionGroup(hand_menu)
        hand_group.setExclusive(True)
        self._hand_actions: dict[str, QAction] = {}
        for hand_code, label in MOUSE_HAND_CHOICES:
            act = QAction(label, hand_menu, checkable=True)
            act.setChecked(self._config.mouse_hand == hand_code)
            act.triggered.connect(lambda checked, h=hand_code: self._set_mouse_hand(h))
            hand_group.addAction(act)
            hand_menu.addAction(act)
            self._hand_actions[hand_code] = act

        menu.addSeparator()

        self._act_click_through = QAction("鼠标穿透（点击直达下层应用）", menu, checkable=True)
        self._act_click_through.setChecked(self._config.click_through)
        self._act_click_through.toggled.connect(self._set_click_through)
        menu.addAction(self._act_click_through)

        self._act_bubbles = QAction("显示按键气泡", menu, checkable=True)
        self._act_bubbles.setChecked(self._config.show_bubbles)
        self._act_bubbles.toggled.connect(self._set_show_bubbles)
        menu.addAction(self._act_bubbles)

        self._act_apm = QAction("显示手速 APM 小角标", menu, checkable=True)
        self._act_apm.setChecked(self._config.show_apm)
        self._act_apm.toggled.connect(self._set_show_apm)
        menu.addAction(self._act_apm)

        self._act_topmost = QAction("始终置顶", menu, checkable=True)
        self._act_topmost.setChecked(self._config.always_on_top)
        self._act_topmost.toggled.connect(self._set_always_on_top)
        menu.addAction(self._act_topmost)

        self._act_autostart = QAction("开机自启", menu, checkable=True)
        self._act_autostart.setChecked(self._config.autostart)
        self._act_autostart.toggled.connect(self._set_autostart)
        menu.addAction(self._act_autostart)

        menu.addSeparator()

        scale_menu = menu.addMenu("缩放大小")
        scale_group = QActionGroup(scale_menu)
        scale_group.setExclusive(True)
        for val in VALID_SCALES:
            act = QAction(f"{int(round(val * 100))}%", scale_menu, checkable=True)
            act.setChecked(abs(self._config.scale - val) < 1e-3)
            act.triggered.connect(lambda checked, s=val: self._set_scale(s))
            scale_group.addAction(act)
            scale_menu.addAction(act)

        opacity_menu = menu.addMenu("不透明度")
        opacity_group = QActionGroup(opacity_menu)
        opacity_group.setExclusive(True)
        for val in VALID_OPACITIES:
            act = QAction(f"{int(round(val * 100))}%", opacity_menu, checkable=True)
            act.setChecked(abs(self._config.opacity - val) < 1e-3)
            act.triggered.connect(lambda checked, o=val: self._set_opacity(o))
            opacity_group.addAction(act)
            opacity_menu.addAction(act)

        menu.addSeparator()

        act_reset_pos = QAction("重置位置到右下角", menu)
        act_reset_pos.triggered.connect(lambda: self.reset_to_bottom_right(save=True))
        menu.addAction(act_reset_pos)

        act_reset_count = QAction("清零今日按键计数", menu)
        act_reset_count.triggered.connect(self._reset_today_count)
        menu.addAction(act_reset_count)

        menu.addSeparator()

        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)
        return menu

    def _populate_skin_menu(self) -> None:
        """(Re)build 切换皮肤: built-in skins + custom skins/<id>/skin.json packs + refresh/open-folder actions."""
        skin_menu = self._skin_menu
        skin_menu.clear()
        self._skin_actions = {}
        skin_group = QActionGroup(skin_menu)
        skin_group.setExclusive(True)
        active_desc = resolve_skin_descriptor(self._config.skin, self._config.coat)

        def _add(desc_id: str) -> None:
            desc = SKIN_REGISTRY[desc_id]
            act = QAction(desc.label, skin_menu, checkable=True)
            act.setChecked(active_desc.id == desc_id)
            act.triggered.connect(lambda checked, did=desc_id: self._select_skin_descriptor(did))
            skin_group.addAction(act)
            skin_menu.addAction(act)
            self._skin_actions[desc_id] = act

        for desc_id, desc in SKIN_REGISTRY.items():
            if desc.builtin:
                _add(desc_id)
        custom_ids = [desc_id for desc_id, desc in SKIN_REGISTRY.items() if not desc.builtin]
        if custom_ids:
            skin_menu.addSeparator()
            for desc_id in custom_ids:
                _add(desc_id)

        skin_menu.addSeparator()
        self._act_refresh_skins = QAction("刷新皮肤列表", skin_menu)
        self._act_refresh_skins.triggered.connect(self.refresh_skin_list)
        skin_menu.addAction(self._act_refresh_skins)
        self._act_open_skins = QAction("打开皮肤文件夹（放入 skins/<皮肤名>/skin.json）", skin_menu)
        self._act_open_skins.triggered.connect(self._open_skins_folder)
        skin_menu.addAction(self._act_open_skins)

    def refresh_skin_list(self) -> None:
        """Re-scan skins/<id>/skin.json, reload sprites, rebuild the menu; fall back if the active skin vanished."""
        refresh_skins()
        self._renderer.reload_skin_assets()
        if self._config.skin not in ("classic", *SKIN_REGISTRY):
            self._config.skin = DEFAULT_SKIN
            self._config.coat = "red"
        self._state.refresh_rig()
        self._state.apply_config(self._config)
        self._populate_skin_menu()
        self._tray.setIcon(create_v2_tray_icon(self._config.coat, self._config.skin))
        self._persist_config()
        self.update()

    def _open_skins_folder(self) -> None:
        skins_dir = desk_layout.SKINS_DIR
        skins_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(skins_dir)))

    def _update_tray_tooltip(self) -> None:
        if not hasattr(self, "_tray"):
            return
        if self._config.click_through:
            self._tray.setToolTip("急柴 ShibaKey V2（鼠标穿透已开启 · 双击托盘恢复拖拽）")
        else:
            self._tray.setToolTip("急柴 ShibaKey V2 - 柴犬键鼠桌宠（双击托盘可召回）")

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # Never silently lock the pet into click-through on double-click!
        # Instead, double-clicking the tray icon always rescues the pet (disables click-through & brings it on-screen).
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            was_ct = self._config.click_through
            if was_ct:
                self._act_click_through.setChecked(False)
            self._on_screen_changed()
            self.show()
            self.raise_()
            if was_ct:
                self._tray.showMessage(
                    "急柴 ShibaKey V2",
                    "已关闭鼠标穿透，现在可以直接拖拽桌宠啦。",
                    QSystemTrayIcon.MessageIcon.Information,
                    2500,
                )

    def _select_skin_descriptor(self, descriptor_id: str) -> None:
        desc = SKIN_REGISTRY.get(descriptor_id, SKIN_REGISTRY[DEFAULT_SKIN])
        self._set_skin(desc.config_skin, desc.coat)

    def _set_skin(self, skin: str, coat: str = "red") -> None:
        desc = resolve_skin_descriptor(skin, coat)
        self._config.skin = desc.config_skin if skin == "classic" else skin
        self._config.coat = desc.coat
        self._state.apply_config(self._config)
        self._tray.setIcon(create_v2_tray_icon(self._config.coat, self._config.skin))
        if desc.id in self._skin_actions:
            self._skin_actions[desc.id].setChecked(True)
        self._persist_config()
        self.update()

    def _set_coat(self, coat: str) -> None:
        self._set_skin("classic", coat)

    def _set_mouse_hand(self, mouse_hand: str) -> None:
        self._config.mouse_hand = "left" if mouse_hand == "left" else "right"
        self._state.apply_config(self._config)
        if self._config.mouse_hand in self._hand_actions:
            self._hand_actions[self._config.mouse_hand].setChecked(True)
        self._persist_config()
        self.update()

    def _set_click_through(self, enabled: bool) -> None:
        changed = self._config.click_through != bool(enabled)
        self._config.click_through = bool(enabled)
        self._apply_native_flags()
        self._update_tray_tooltip()
        self._persist_config()
        if changed and self._config.click_through and hasattr(self, "_tray") and self._tray.isVisible():
            self._tray.showMessage(
                "已开启鼠标穿透",
                "点击将直达下层窗口（无法直接拖拽桌宠）。如需恢复拖拽，请双击或右键右下角托盘图标关闭。",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )

    def _set_show_bubbles(self, enabled: bool) -> None:
        self._config.show_bubbles = enabled
        self._state.apply_config(self._config)
        self._persist_config()
        self.update()

    def _set_show_apm(self, enabled: bool) -> None:
        self._config.show_apm = enabled
        self._state.apply_config(self._config)
        self._persist_config()
        self.update()

    def _set_always_on_top(self, enabled: bool) -> None:
        self._config.always_on_top = enabled
        self._apply_native_flags()
        self._persist_config()

    def _set_autostart(self, enabled: bool) -> None:
        ok = set_autostart(enabled)
        self._config.autostart = enabled if ok else is_autostart_enabled()
        self._act_autostart.blockSignals(True)
        self._act_autostart.setChecked(self._config.autostart)
        self._act_autostart.blockSignals(False)
        self._persist_config()

    def _set_scale(self, scale: float) -> None:
        old_br = self.geometry().bottomRight()
        self._config.scale = scale
        self._apply_geometry(initial=False)
        clamped = self._clamp_to_virtual_desktop(
            old_br.x() - self.width() + 1,
            old_br.y() - self.height() + 1,
            self.width(),
            self.height(),
        )
        self.move(clamped)
        self._config.window_x = clamped.x()
        self._config.window_y = clamped.y()
        self._persist_config()
        self.update()

    def _set_opacity(self, opacity: float) -> None:
        self._config.opacity = opacity
        self._persist_config()
        self.update()

    def _reset_today_count(self) -> None:
        self._state.reset_today_count(date.today().isoformat())
        self._persist_config()
        self.update()

    def _persist_config(self) -> None:
        self._config.today_date = self._state.today_date
        self._config.today_key_count = self._state.today_key_count
        self._state.counter_dirty = False
        try:
            save_config(self._config, self._config_path)
        except OSError:
            pass

    def _quit_app(self) -> None:
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _on_tick(self) -> None:
        now = time.perf_counter()
        dt = now - self._last_tick
        self._last_tick = now

        today_iso = date.today().isoformat()
        if self._listener is not None:
            events = self._listener.drain_events()
            if events:
                self._state.process_input_events(events, today_iso=today_iso)

        cursor_pos = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor_pos) or QGuiApplication.primaryScreen()
        if screen is not None:
            srect = screen.geometry()
            nx = (cursor_pos.x() - srect.left()) / max(1, srect.width() - 1)
            ny = (cursor_pos.y() - srect.top()) / max(1, srect.height() - 1)
        else:
            nx, ny = 0.5, 0.5

        local_pt = self.mapFromGlobal(cursor_pos)
        if 0 <= local_pt.x() <= self.width() and 0 <= local_pt.y() <= self.height():
            lx = local_pt.x() / self._config.scale
            ly = local_pt.y() / self._config.scale
        else:
            lx, ly = None, None

        self._state.update_cursor(nx, ny, lx, ly, dt=dt)
        self._state.step(dt)

        if self._state.counter_dirty and (now - self._last_save_check) >= 10.0:
            self._last_save_check = now
            self._persist_config()

        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        # Clear surface to 100% transparent before drawing character & peripherals
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        self._renderer.render(
            painter,
            self._state,
            scale=self._config.scale,
            opacity=self._config.opacity,
        )
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and not self._config.click_through:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton and not self._config.click_through:
            self._menu.popup(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            gpos = event.globalPosition().toPoint()
            raw = gpos - self._drag_offset
            clamped = self._clamp_to_virtual_desktop(raw.x(), raw.y(), self.width(), self.height(), anchor=gpos)
            self.move(clamped)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            gpos = event.globalPosition().toPoint()
            pos = self._clamp_to_virtual_desktop(self.pos().x(), self.pos().y(), self.width(), self.height(), anchor=gpos)
            if pos != self.pos():
                self.move(pos)
            self._config.window_x = pos.x()
            self._config.window_y = pos.y()
            self._persist_config()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._timer.isActive():
            self._timer.stop()
        if self._listener is not None:
            self._listener.stop()
        self._persist_config()
        if hasattr(self, "_tray"):
            self._tray.hide()
        super().closeEvent(event)
