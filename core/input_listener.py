"""Global Windows Raw Input listener for ShibaKey V2."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import queue
import sys
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class KeyInputEvent:
    code: str
    is_down: bool


@dataclass(frozen=True)
class MouseInputEvent:
    dx: int = 0
    dy: int = 0
    left_down: bool | None = None
    right_down: bool | None = None
    middle_down: bool | None = None
    wheel_delta: int = 0


WM_INPUT = 0x00FF
WM_QUIT = 0x0012
RIM_TYPEMOUSE = 0
RIM_TYPEKEYBOARD = 1
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x00000100

RI_KEY_BREAK = 0x0001
RI_KEY_E0 = 0x0002

RI_MOUSE_LEFT_BUTTON_DOWN = 0x0001
RI_MOUSE_LEFT_BUTTON_UP = 0x0002
RI_MOUSE_RIGHT_BUTTON_DOWN = 0x0004
RI_MOUSE_RIGHT_BUTTON_UP = 0x0008
RI_MOUSE_MIDDLE_BUTTON_DOWN = 0x0010
RI_MOUSE_MIDDLE_BUTTON_UP = 0x0020
RI_MOUSE_WHEEL = 0x0400

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_NUMPAD0 = 0x60
VK_NUMPAD9 = 0x69
VK_F1 = 0x70
VK_F12 = 0x7B

_STATIC_VK_MAP: dict[int, str] = {
    0x08: "BACK",
    0x09: "TAB",
    0x0D: "ENTER",
    0x13: "PAUSE",
    0x14: "CAPS",
    0x1B: "ESC",
    0x20: "SPACE",
    0x21: "PGUP",
    0x22: "PGDN",
    0x23: "END",
    0x24: "HOME",
    0x25: "LEFT",
    0x26: "UP",
    0x27: "RIGHT",
    0x28: "DOWN",
    0x2C: "PRINTSCREEN",
    0x2D: "INSERT",
    0x2E: "DELETE",
    0x5B: "LWIN",
    0x5C: "RWIN",
    0x5D: "APPS",
    0x6A: "NUM_MUL",
    0x6B: "NUM_ADD",
    0x6D: "NUM_SUB",
    0x6E: "NUM_DOT",
    0x6F: "NUM_DIV",
    0x90: "NUMLOCK",
    0x91: "SCROLL",
    0xA0: "LSHIFT",
    0xA1: "RSHIFT",
    0xA2: "LCTRL",
    0xA3: "RCTRL",
    0xA4: "LALT",
    0xA5: "RALT",
    0xBA: "SEMICOLON",
    0xBB: "EQUAL",
    0xBC: "COMMA",
    0xBD: "MINUS",
    0xBE: "PERIOD",
    0xBF: "SLASH",
    0xC0: "GRAVE",
    0xDB: "LBRACKET",
    0xDC: "BACKSLASH",
    0xDD: "RBRACKET",
    0xDE: "QUOTE",
}


def map_win32_vkey(vkey: int, make_code: int = 0, flags: int = 0) -> str | None:
    if vkey == 0xFF or vkey == 0:
        return None
    is_e0 = bool(flags & RI_KEY_E0)
    if vkey == VK_SHIFT:
        return "RSHIFT" if make_code == 0x36 else "LSHIFT"
    if vkey == VK_CONTROL:
        return "RCTRL" if is_e0 else "LCTRL"
    if vkey == VK_MENU:
        return "RALT" if is_e0 else "LALT"
    if 0x30 <= vkey <= 0x39 or 0x41 <= vkey <= 0x5A:
        return chr(vkey)
    if VK_NUMPAD0 <= vkey <= VK_NUMPAD9:
        return f"NUM{vkey - VK_NUMPAD0}"
    if VK_F1 <= vkey <= VK_F12:
        return f"F{vkey - VK_F1 + 1}"
    return _STATIC_VK_MAP.get(vkey)


if sys.platform == "win32":
    HWND_MESSAGE = wintypes.HWND(-3)

    class _WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    class _RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [
            ("usUsagePage", wintypes.USHORT),
            ("usUsage", wintypes.USHORT),
            ("dwFlags", wintypes.DWORD),
            ("hwndTarget", wintypes.HWND),
        ]

    class _RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [
            ("dwType", wintypes.DWORD),
            ("dwSize", wintypes.DWORD),
            ("hDevice", wintypes.HANDLE),
            ("wParam", wintypes.WPARAM),
        ]

    class _RAWMOUSE_BUTTONS(ctypes.Structure):
        _fields_ = [
            ("usButtonFlags", wintypes.USHORT),
            ("usButtonData", wintypes.USHORT),
        ]

    class _RAWMOUSE_UNION(ctypes.Union):
        _fields_ = [
            ("ulButtons", wintypes.ULONG),
            ("buttons", _RAWMOUSE_BUTTONS),
        ]

    class _RAWMOUSE(ctypes.Structure):
        _fields_ = [
            ("usFlags", wintypes.USHORT),
            ("u", _RAWMOUSE_UNION),
            ("ulRawButtons", wintypes.ULONG),
            ("lLastX", wintypes.LONG),
            ("lLastY", wintypes.LONG),
            ("ulExtraInformation", wintypes.ULONG),
        ]

    class _RAWKEYBOARD(ctypes.Structure):
        _fields_ = [
            ("MakeCode", wintypes.USHORT),
            ("Flags", wintypes.USHORT),
            ("Reserved", wintypes.USHORT),
            ("VKey", wintypes.USHORT),
            ("Message", wintypes.UINT),
            ("ExtraInformation", wintypes.ULONG),
        ]


class RawInputListener:
    """Background Win32 Raw Input listener pushing normalized events to a thread-safe queue."""

    def __init__(self) -> None:
        self._queue: queue.SimpleQueue[KeyInputEvent | MouseInputEvent] = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self._hwnd: int | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._stop_requested = False
        self._wndproc_ref = None
        self.last_error: str = ""

    def start(self) -> bool:
        if sys.platform != "win32":
            self.last_error = "Raw Input listener is only supported on Windows."
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop_requested = False
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, name="ShibaV2RawInput", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._hwnd is not None and not self.last_error

    def stop(self) -> None:
        self._stop_requested = True
        if sys.platform == "win32" and self._thread_id is not None:
            user32 = ctypes.windll.user32
            user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.PostThreadMessageW.restype = wintypes.BOOL
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=1.5)
        self._thread = None
        self._hwnd = None
        self._thread_id = None

    def drain_events(self) -> list[KeyInputEvent | MouseInputEvent]:
        events: list[KeyInputEvent | MouseInputEvent] = []
        while True:
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return events

    def _run_loop(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.GetRawInputData.argtypes = [
            wintypes.HANDLE,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.UINT),
            wintypes.UINT,
        ]
        user32.GetRawInputData.restype = wintypes.UINT

        wndproc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        )

        def wndproc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_INPUT:
                self._handle_wm_input(user32, lparam)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = wndproc_type(wndproc)
        hinst = kernel32.GetModuleHandleW(None)
        class_name = f"ShibaV2RawInput_{threading.get_ident()}"

        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = class_name

        if not user32.RegisterClassExW(ctypes.byref(wc)):
            self.last_error = f"RegisterClassExW failed: {ctypes.get_last_error()}"
            self._ready.set()
            return

        hwnd = user32.CreateWindowExW(
            0, class_name, "ShibaV2RawSink", 0, 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None
        )
        if not hwnd:
            self.last_error = f"CreateWindowExW failed: {ctypes.get_last_error()}"
            user32.UnregisterClassW(class_name, hinst)
            self._ready.set()
            return

        devices = (_RAWINPUTDEVICE * 2)(
            _RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd),
            _RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd),
        )
        if not user32.RegisterRawInputDevices(devices, 2, ctypes.sizeof(_RAWINPUTDEVICE)):
            self.last_error = f"RegisterRawInputDevices failed: {ctypes.get_last_error()}"
            user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(class_name, hinst)
            self._ready.set()
            return

        self._hwnd = hwnd
        self._thread_id = kernel32.GetCurrentThreadId()
        self.last_error = ""
        self._ready.set()

        msg = wintypes.MSG()
        while not self._stop_requested:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.DestroyWindow(hwnd)
        user32.UnregisterClassW(class_name, hinst)

    def _handle_wm_input(self, user32: ctypes.WinDLL, lparam: int) -> None:
        header_size = ctypes.sizeof(_RAWINPUTHEADER)
        data_size = wintypes.UINT(0)
        hraw = wintypes.HANDLE(lparam)

        res = user32.GetRawInputData(hraw, RID_INPUT, None, ctypes.byref(data_size), header_size)
        if res == 0xFFFFFFFF or data_size.value < header_size:
            return

        buf = ctypes.create_string_buffer(data_size.value)
        copied = user32.GetRawInputData(hraw, RID_INPUT, buf, ctypes.byref(data_size), header_size)
        if copied == 0xFFFFFFFF or copied < header_size:
            return

        header = _RAWINPUTHEADER.from_buffer_copy(buf.raw[:header_size])
        if header.dwType == RIM_TYPEKEYBOARD and copied >= header_size + ctypes.sizeof(_RAWKEYBOARD):
            kb = _RAWKEYBOARD.from_buffer_copy(buf.raw[header_size : header_size + ctypes.sizeof(_RAWKEYBOARD)])
            code = map_win32_vkey(kb.VKey, kb.MakeCode, kb.Flags)
            if code is not None:
                self._queue.put(KeyInputEvent(code=code, is_down=not bool(kb.Flags & RI_KEY_BREAK)))
        elif header.dwType == RIM_TYPEMOUSE and copied >= header_size + ctypes.sizeof(_RAWMOUSE):
            ms = _RAWMOUSE.from_buffer_copy(buf.raw[header_size : header_size + ctypes.sizeof(_RAWMOUSE)])
            bflags = ms.u.buttons.usButtonFlags
            left_down = True if (bflags & RI_MOUSE_LEFT_BUTTON_DOWN) else (False if (bflags & RI_MOUSE_LEFT_BUTTON_UP) else None)
            right_down = True if (bflags & RI_MOUSE_RIGHT_BUTTON_DOWN) else (False if (bflags & RI_MOUSE_RIGHT_BUTTON_UP) else None)
            middle_down = True if (bflags & RI_MOUSE_MIDDLE_BUTTON_DOWN) else (False if (bflags & RI_MOUSE_MIDDLE_BUTTON_UP) else None)
            wheel_delta = 0
            if bflags & RI_MOUSE_WHEEL:
                raw_delta = ms.u.buttons.usButtonData
                wheel_delta = raw_delta - 0x10000 if raw_delta >= 0x8000 else raw_delta

            if ms.lLastX or ms.lLastY or left_down is not None or right_down is not None or middle_down is not None or wheel_delta:
                self._queue.put(
                    MouseInputEvent(
                        dx=int(ms.lLastX),
                        dy=int(ms.lLastY),
                        left_down=left_down,
                        right_down=right_down,
                        middle_down=middle_down,
                        wheel_delta=wheel_delta,
                    )
                )
