"""Render V2 2x2 showcase: default right-hand mouse, rush '> <', petting '^ ^', black skin + left-hand mouse."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

from core.config import ShibaV2Config
from core.desk_layout import BASE_HEIGHT, BASE_WIDTH, refresh_skins
from core.input_listener import KeyInputEvent, MouseInputEvent
from core.shiba_renderer import ShibaV2Renderer
from core.shiba_state import ShibaV2State


DEFAULT_BRAIN_OUT = Path(
    r"C:\Users\Jack\.gemini\antigravity\brain\317ed183-080f-4326-bc72-b3eb96326ce4\v2_final_preview.png"
)


def _draw_mock_desktop(p: QPainter, w: float, h: float, dark: bool) -> None:
    """Draw a simulated background app window + text lines to prove zero rectangular pet frame."""
    p.fillRect(QRectF(0, 0, w, h), QColor("#1C2128") if dark else QColor("#DCE6F2"))
    card_bg = QColor("#262C36") if dark else QColor("#FFFFFF")
    card_border = QColor("#3B4454") if dark else QColor("#C5D2E0")
    p.setPen(QPen(card_border, 1.5))
    p.setBrush(card_bg)
    p.drawRoundedRect(QRectF(18, 42, w - 95, h - 68), 10.0, 10.0)

    line_col = QColor("#374151") if dark else QColor("#E6EEF6")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(line_col)
    for idx in range(7):
        lw = 180 if idx % 2 == 0 else 235
        p.drawRoundedRect(QRectF(36, 66 + idx * 28, lw, 10), 4.0, 4.0)


def _render_card(title: str, state: ShibaV2State, renderer: ShibaV2Renderer, dark: bool, dpr: float = 2.0) -> QImage:
    w = int(BASE_WIDTH * dpr)
    h = int((BASE_HEIGHT + 34) * dpr)
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(dpr, dpr)

    _draw_mock_desktop(p, BASE_WIDTH, BASE_HEIGHT + 34, dark=dark)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(18, 22, 28, 195))
    p.drawRect(QRectF(0, 0, BASE_WIDTH, 28))
    p.setPen(QColor("#FFF8EE"))
    p.setFont(QFont("Microsoft YaHei UI", 9, QFont.Weight.Bold))
    p.drawText(QRectF(10, 0, BASE_WIDTH - 20, 28), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)

    p.translate(0, 30)
    renderer.render(p, state, scale=1.0)
    p.end()
    return img


def _rush(state: ShibaV2State) -> None:
    burst = ["A", "S", "D", "F", "J", "K", "L", "SPACE"]
    for i in range(22):
        k = burst[i % len(burst)]
        state.process_input_events([KeyInputEvent(k, True), KeyInputEvent(k, False)])
        for _ in range(5):
            state.step(0.016)
    state.blink_amount = 0.0
    state.process_input_events([KeyInputEvent("J", True)])
    state.step(0.016)


def _pet(state: ShibaV2State) -> None:
    cx, cy = state.rig.pet_head_cx, state.rig.pet_head_cy
    state.update_cursor(0.5, 0.35, cx - 22.0, cy, dt=0.016)
    for i in range(18):
        state.update_cursor(0.5, 0.35, cx + (22.0 if i % 2 == 0 else -22.0), cy, dt=0.016)
        state.step(0.04)


KEMONOMIMI_SKINS = (
    # (skin_id, title, dark_desktop, typed key, apm, key count)
    ("squirrel_maid", "1. 兽娘 · 松鼠娘（浅色桌面）", False, "J", 58, 642),
    ("raccoon_hat", "2. 兽娘 · 浣熊娘（深色桌面）", True, "SPACE", 86, 1280),
    ("honey_bear", "3. 兽娘 · 熊娘（浅色桌面）", False, "K", 45, 519),
    ("shiba_school", "4. 兽娘 · 柴犬娘（深色桌面）", True, "ENTER", 94, 1856),
)


def render_kemonomimi_showcase(out: Path) -> None:
    """2x2 showcase of the 4 shipped kemonomimi skins with mousepad, waist-aligned keyboard, bubbles and APM pill."""
    _ = QApplication.instance() or QApplication([])
    refresh_skins()
    renderer = ShibaV2Renderer()
    cards: list[QImage] = []
    for skin_id, title, dark, key, apm, count in KEMONOMIMI_SKINS:
        cfg = ShibaV2Config(skin=skin_id, mouse_hand="right", show_apm=True, show_bubbles=True, today_key_count=count)
        st = ShibaV2State(cfg, today_iso="2026-11-27")
        st.update_cursor(0.4, 0.5)
        st.process_input_events([MouseInputEvent(dx=-6, dy=2, left_down=True)])
        st.step(0.018)
        st.process_input_events([KeyInputEvent(key, True)])
        st.step(0.018)
        st.apm = float(apm)
        st.blink_amount = 0.0
        cards.append(_render_card(title, st, renderer, dark=dark))
    cw, ch = cards[0].width(), cards[0].height()
    sheet = QImage(cw * 2, ch * 2, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#11151C"))
    sp = QPainter(sheet)
    for idx, card in enumerate(cards):
        sp.drawImage((idx % 2) * cw, (idx // 2) * ch, card)
    sp.setPen(QPen(QColor(255, 255, 255, 50), 2))
    sp.drawLine(cw, 0, cw, ch * 2)
    sp.drawLine(0, ch, cw * 2, ch)
    sp.end()
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(out))
    print("Saved kemonomimi showcase:", out)


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--kemonomimi":
        render_kemonomimi_showcase(Path(sys.argv[2]))
        return
    _ = QApplication.instance() or QApplication([])
    renderer = ShibaV2Renderer()
    cards: list[QImage] = []

    # 1. Default (classic_red, mouse_hand="right"): mouse on viewer's LEFT, Shiba center, keyboard on viewer's RIGHT.
    s1 = ShibaV2State(ShibaV2Config(), today_iso="2026-11-27")
    s1.update_cursor(0.3, 0.45)
    s1.process_input_events([MouseInputEvent(dx=-8, dy=2, left_down=True)])
    s1.step(0.02)
    s1.process_input_events([KeyInputEvent("J", True)])
    s1.step(0.02)
    s1.blink_amount = 0.0
    cards.append(_render_card("1. 默认·柴犬右手拿鼠标 (鼠标在左 / 键盘在右)", s1, renderer, dark=False))

    # 2. Rush mode '> <' + sweat drops + palm-slap burst
    s2 = ShibaV2State(ShibaV2Config(), today_iso="2026-11-27")
    _rush(s2)
    cards.append(_render_card("2. 急柴 > < 狂拍模式 (赤柴)", s2, renderer, dark=True))

    # 3. Petting '^ ^' + hearts, switched to white skin
    s3 = ShibaV2State(ShibaV2Config(skin="classic_white"), today_iso="2026-11-27")
    _pet(s3)
    cards.append(_render_card("3. 切换皮肤·白柴 摸头 ^ ^ 飘爱心", s3, renderer, dark=False))

    # 4. Black skin + left-hand mouse: keyboard on viewer's left, mouse on viewer's right
    s4 = ShibaV2State(ShibaV2Config(skin="classic_black", mouse_hand="left"), today_iso="2026-11-27")
    s4.update_cursor(0.7, 0.5)
    s4.process_input_events([MouseInputEvent(dx=8, dy=1, left_down=True)])
    s4.step(0.02)
    s4.process_input_events([KeyInputEvent("F", True), KeyInputEvent("SPACE", True)])
    s4.step(0.02)
    s4.blink_amount = 0.0
    cards.append(_render_card("4. 黑柴 + 柴犬左手拿鼠标 (键盘在左 / 鼠标在右)", s4, renderer, dark=True))

    cw, ch = cards[0].width(), cards[0].height()
    sheet = QImage(cw * 2, ch * 2, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#11151C"))
    sp = QPainter(sheet)
    sp.drawImage(0, 0, cards[0])
    sp.drawImage(cw, 0, cards[1])
    sp.drawImage(0, ch, cards[2])
    sp.drawImage(cw, ch, cards[3])
    sp.setPen(QPen(QColor(255, 255, 255, 50), 2))
    sp.drawLine(cw, 0, cw, ch * 2)
    sp.drawLine(0, ch, cw * 2, ch)
    sp.end()

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_BRAIN_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(out))
    print("Saved V2 preview sheet:", out)


if __name__ == "__main__":
    main()
