"""Hybrid high-DPI SKIN_REGISTRY sprite + hand-drawn ink vector renderer for ShibaKey V2."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

from core.desk_layout import (
    BASE_WIDTH,
    SKIN_REGISTRY,
    KeyCapSpec,
    SkinDescriptor,
    SkinRig,
    get_skin_rig,
    resolve_skin_descriptor,
)
from core.paths import get_assets_dir, is_frozen
from core.shiba_state import FloatingHeart, KeyBubble, ShibaV2State, ShortPawState, SweatDrop


def _ensure_classic_assets(assets_dir: Path) -> None:
    if (assets_dir / "body_happy_red.png").exists() or is_frozen():
        return
    from build_assets import build_all_assets

    build_all_assets(assets_dir)


class ShibaV2Renderer:
    """Renders any registered character skin from SKIN_REGISTRY plus compact keyboard & wireless mouse."""

    def __init__(self, assets_dir: Path | None = None) -> None:
        self._assets_dir = Path(assets_dir) if assets_dir is not None else get_assets_dir()
        _ensure_classic_assets(self._assets_dir)

        self._pixmaps: dict[str, QPixmap] = {}
        self._load_registered_assets()

        self._bubble_font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        self._hud_font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        self._key_font = QFont("Segoe UI", 4, QFont.Weight.Bold)
        self._key_mod_font = QFont("Segoe UI", 3, QFont.Weight.Bold)

    def _get_pixmap(self, filename: str | None, base_dir: str | None = None) -> QPixmap | None:
        """Load a skin sprite from the shared assets dir or a custom skin pack folder (cached by full path)."""
        if not filename:
            return None
        path = (Path(base_dir) if base_dir else self._assets_dir) / filename
        key = str(path)
        cached = self._pixmaps.get(key)
        if cached is not None and not cached.isNull():
            return cached
        if not path.exists():
            return None
        pix = QPixmap(key)
        if pix.isNull():
            return None
        self._pixmaps[key] = pix
        return pix

    def _load_registered_assets(self) -> None:
        for desc in SKIN_REGISTRY.values():
            for fname in (
                desc.body_normal_asset,
                desc.body_happy_asset,
                desc.body_eyeless_asset,
                desc.body_snack_asset,
                desc.paw_down_asset,
                desc.paw_up_asset,
                desc.tail_asset,
                desc.shoulder_overlay_asset,
            ):
                if fname:
                    self._get_pixmap(fname, desc.assets_dir)

    def reload_skin_assets(self) -> None:
        """Clear cached pixmaps so replaced/new skin PNGs (incl. custom packs) are reloaded cleanly."""
        self._pixmaps.clear()
        self._load_registered_assets()

    def _is_skin_ready(self, desc: SkinDescriptor) -> bool:
        required = [desc.body_happy_asset, desc.body_eyeless_asset, desc.paw_down_asset, desc.paw_up_asset]
        if desc.body_normal_asset:
            required.append(desc.body_normal_asset)
        if desc.body_snack_asset:
            required.append(desc.body_snack_asset)
        if desc.tail_asset:
            required.append(desc.tail_asset)
        if desc.shoulder_overlay_asset:
            required.append(desc.shoulder_overlay_asset)
        return all(self._get_pixmap(f, desc.assets_dir) is not None for f in required)

    def render(
        self,
        painter: QPainter,
        state: ShibaV2State,
        scale: float = 1.0,
        opacity: float = 1.0,
    ) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if opacity < 0.999:
            painter.setOpacity(opacity)
        if scale != 1.0:
            painter.scale(scale, scale)

        desc = resolve_skin_descriptor(state.config.skin, state.config.coat)
        rig = state.rig
        if not self._is_skin_ready(desc):
            desc = resolve_skin_descriptor("classic", state.config.coat)
            rig = get_skin_rig("classic", state.config.coat)

        outline_ink = QColor(rig.ink_color)
        hide_slap_paws = desc.supports_idle_snack and state.idle_snacking

        # 1. Shiba Character Body (& separate wagging tail if present in SkinDescriptor)
        self._draw_skin_body(painter, state, desc, rig)

        # 2. Compact Keyboard, Kawaii Desk Mousepad & Plump Wireless Mouse
        self._draw_keyboard(painter, state, desc, outline_ink)
        self._draw_mousepad(painter, state, desc, outline_ink)
        self._draw_mouse(painter, state, desc, outline_ink)

        # 3. Articulated Sleeve Arms (kemonomimi) or Short Chubby Slapping Paws (classic Shiba)
        if not hide_slap_paws:
            if desc.arm_mode == "sleeve_arm":
                self._draw_articulated_sleeve_arms(painter, state, desc, rig, outline_ink)
            else:
                self._draw_short_paws(painter, state, desc, rig)

        # 4. Particles & optional HUD
        self._draw_sweats(painter, state.sweats, outline_ink)
        self._draw_hearts(painter, state.hearts, outline_ink)
        if state.config.show_bubbles:
            self._draw_bubbles(painter, state.bubbles, outline_ink)
        if state.config.show_apm:
            self._draw_apm_badge(painter, state)

        painter.restore()

    def _draw_skin_body(
        self,
        painter: QPainter,
        state: ShibaV2State,
        desc: SkinDescriptor,
        rig: SkinRig,
    ) -> None:
        painter.save()
        painter.translate(rig.pivot_x, rig.pivot_y + state.body_bob)
        painter.rotate(state.body_lean_deg)
        painter.translate(-rig.pivot_x, -rig.pivot_y)

        dest_rect = QRectF(rig.shiba_x, rig.shiba_y, rig.shiba_w, rig.shiba_h)

        if rig.has_separate_tail and desc.tail_asset:
            tail_pix = self._get_pixmap(desc.tail_asset, desc.assets_dir)
            if tail_pix is not None:
                wag_amp = 9.5 + state.rush_level * 11.0 + (8.0 if state.pet_energy > 0.25 else 0.0)
                wag_deg = math.sin(state.tail_phase) * wag_amp
                painter.save()
                painter.translate(rig.tail_pivot_x, rig.tail_pivot_y)
                painter.rotate(wag_deg)
                painter.translate(-rig.tail_pivot_x, -rig.tail_pivot_y)
                painter.drawPixmap(dest_rect, tail_pix, QRectF(tail_pix.rect()))
                painter.restore()

        if desc.supports_idle_snack and state.idle_snacking and desc.body_snack_asset:
            snack_pix = self._get_pixmap(desc.body_snack_asset, desc.assets_dir)
            if snack_pix is not None:
                painter.drawPixmap(dest_rect, snack_pix, QRectF(snack_pix.rect()))
                painter.restore()
                return

        if desc.eye_mode == "anime":
            if state.pet_energy > 0.25:
                body_asset = desc.body_happy_asset
                draw_dyn_eyes = False
            elif state.rush_level >= 0.55 or state.blink_amount > 0.62:
                body_asset = desc.body_eyeless_asset
                draw_dyn_eyes = True
            else:
                body_asset = desc.body_normal_asset or desc.body_happy_asset
                draw_dyn_eyes = False
        else:
            use_happy_art = (state.pet_energy > 0.25) or (
                (not desc.supports_idle_snack) and state.idle_smile and state.rush_level < 0.2
            )
            body_asset = desc.body_happy_asset if use_happy_art else desc.body_eyeless_asset
            draw_dyn_eyes = not use_happy_art

        body_pix = self._get_pixmap(body_asset, desc.assets_dir)
        if body_pix is not None:
            painter.drawPixmap(dest_rect, body_pix, QRectF(body_pix.rect()))

        if draw_dyn_eyes:
            self._draw_dynamic_eyes(painter, state, rig)

        painter.restore()

    def _draw_dynamic_eyes(self, painter: QPainter, state: ShibaV2State, rig: SkinRig) -> None:
        blink = state.blink_amount
        rush = state.rush_level
        es = rig.eye_scale
        ink = QColor(rig.ink_color)

        rad = math.radians(-rig.head_tilt_deg)
        gx = state.eye_look_x * 2.3 * es
        gy = state.eye_look_y * 1.8 * es
        lx = gx * math.cos(rad) - gy * math.sin(rad)
        ly = gx * math.sin(rad) + gy * math.cos(rad)

        eyes = ((rig.left_eye_x, rig.left_eye_y, -1.0), (rig.right_eye_x, rig.right_eye_y, 1.0))
        for ex, ey, sign in eyes:
            painter.save()
            painter.translate(ex, ey)
            painter.rotate(rig.head_tilt_deg)

            if blink > 0.62:
                arc = QPainterPath()
                arc.moveTo(-8.0 * es, 0.5 * es)
                arc.quadTo(0.0, 3.2 * es, 8.0 * es, 0.5 * es)
                painter.setPen(QPen(ink, 3.2 * max(0.72, es), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(arc)
            elif rush >= 0.55:
                chev = QPainterPath()
                if sign < 0:  # Left eye: '>'
                    chev.moveTo(-7.5 * es, -5.2 * es)
                    chev.lineTo(6.5 * es, 0.2 * es)
                    chev.lineTo(-7.5 * es, 5.6 * es)
                else:  # Right eye: '<'
                    chev.moveTo(7.5 * es, -5.2 * es)
                    chev.lineTo(-6.5 * es, 0.2 * es)
                    chev.lineTo(7.5 * es, 5.6 * es)
                painter.setPen(
                    QPen(
                        ink,
                        3.5 * max(0.72, es),
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin,
                    )
                )
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(chev)
            else:
                ry = 7.4 * es * (1.0 - 0.65 * blink)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(ink)
                painter.drawEllipse(QPointF(0.0, 0.0), 7.0 * es, ry)

                painter.setBrush(QColor("#FFFFFF"))
                painter.drawEllipse(
                    QPointF(lx - 1.9 * es, ly - 2.1 * es),
                    2.6 * es,
                    2.4 * es * (1.0 - 0.4 * blink),
                )
                painter.drawEllipse(QPointF(lx + 2.3 * es, ly + 2.0 * es), 1.2 * es, 1.2 * es)

            painter.restore()

    def _draw_keyboard(
        self,
        painter: QPainter,
        state: ShibaV2State,
        desc: SkinDescriptor,
        outline_ink: QColor,
    ) -> None:
        layout = state.layout
        is_xmas = desc.keyboard_theme == "christmas"
        tl = QPointF(layout.kb_center_x - layout.kb_top_w * 0.5, layout.kb_top_y)
        tr = QPointF(layout.kb_center_x + layout.kb_top_w * 0.5, layout.kb_top_y)
        br = QPointF(layout.kb_center_x + layout.kb_bot_w * 0.5, layout.kb_bottom_y)
        bl = QPointF(layout.kb_center_x - layout.kb_bot_w * 0.5, layout.kb_bottom_y)

        painter.save()
        lip_h = 7.5
        chassis_lip = QPolygonF(
            [
                bl,
                br,
                QPointF(br.x() - 1.5, br.y() + lip_h),
                QPointF(bl.x() + 1.5, bl.y() + lip_h),
            ]
        )
        painter.setPen(QPen(outline_ink, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(QColor("#2B593D") if is_xmas else QColor("#D5C7B4"))
        painter.drawPolygon(chassis_lip)

        deck_poly = QPolygonF([tl, tr, br, bl])
        deck_grad = QLinearGradient(tl.x(), tl.y(), bl.x(), bl.y())
        if is_xmas:
            deck_grad.setColorAt(0.0, QColor("#FAF5EA"))
            deck_grad.setColorAt(1.0, QColor("#E9DEC8"))
        else:
            deck_grad.setColorAt(0.0, QColor("#F6EFE3"))
            deck_grad.setColorAt(1.0, QColor("#E7DBC8"))
        painter.setBrush(QBrush(deck_grad))
        painter.drawPolygon(deck_poly)

        for spec in layout.ordered_keys:
            glow = state.key_press_glow.get(spec.code, 0.0)
            self._draw_keycap(painter, spec, glow, outline_ink, keyboard_theme=desc.keyboard_theme)

        painter.restore()

    def _draw_keycap(
        self,
        painter: QPainter,
        spec: KeyCapSpec,
        glow: float,
        outline_ink: QColor,
        keyboard_theme: str = "classic",
    ) -> None:
        press_y = 1.8 * glow
        half_tw = spec.top_w * 0.5
        half_bw = spec.bot_w * 0.5
        y0 = spec.cy - spec.h * 0.5 + press_y
        y1 = spec.cy + spec.h * 0.5 + press_y * 0.35
        is_xmas = keyboard_theme == "christmas"

        legend_color = QColor("#4A3828") if glow < 0.5 else QColor("#2D1504")
        if is_xmas:
            if glow > 0.08:
                top_color = QColor("#FFD046") if glow > 0.6 else QColor("#FFE796")
                skirt_color = QColor("#C68914")
                border_color = outline_ink
            elif spec.accent == "warm":
                top_color = QColor("#D94238")
                skirt_color = QColor("#9E2821")
                border_color = QColor("#4D1815")
                legend_color = QColor("#FFF9EE")
            elif spec.accent == "mod":
                top_color = QColor("#3A7A52")
                skirt_color = QColor("#255437")
                border_color = QColor("#1C3D28")
                legend_color = QColor("#F8F4E8")
            else:
                top_color = QColor("#FFFDF8")
                skirt_color = QColor("#D6CDBE")
                border_color = QColor("#574A3E")
        else:
            if glow > 0.08:
                top_color = QColor("#FFB638") if glow > 0.6 else QColor("#FFDC82")
                skirt_color = QColor("#D47B18")
                border_color = outline_ink
            elif spec.accent == "warm":
                top_color = QColor("#FFCC66")
                skirt_color = QColor("#D69B38")
                border_color = QColor("#543A22")
            elif spec.accent == "mod":
                top_color = QColor("#E6DDD0")
                skirt_color = QColor("#BFB4A3")
                border_color = QColor("#594B3E")
            else:
                top_color = QColor("#FFFDF8")
                skirt_color = QColor("#D1C6B6")
                border_color = QColor("#5E5043")

        skirt_offset = 1.9 * (1.0 - 0.65 * glow)
        skirt_poly = QPolygonF(
            [
                QPointF(spec.cx - half_bw, y1 - 0.8),
                QPointF(spec.cx + half_bw, y1 - 0.8),
                QPointF(spec.cx + half_bw, y1 + skirt_offset),
                QPointF(spec.cx - half_bw, y1 + skirt_offset),
            ]
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(skirt_color)
        painter.drawPolygon(skirt_poly)

        top_poly = QPolygonF(
            [
                QPointF(spec.cx - half_tw, y0),
                QPointF(spec.cx + half_tw, y0),
                QPointF(spec.cx + half_bw, y1),
                QPointF(spec.cx - half_bw, y1),
            ]
        )
        painter.setPen(QPen(border_color, 0.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(top_color)
        painter.drawPolygon(top_poly)

        if spec.code != "SPACE" and (len(spec.label) <= 1 or spec.u_w >= 1.25 or spec.code == "ESC"):
            # Render rotated keycap legend via vector QPainterPath (avoids Qt6 DirectWrite rotated glyph-cache leak
            # into upright single-letter bubbles at fractional widget scales like 75% / 125%!).
            painter.save()
            painter.translate(spec.cx, 0.5 * (y0 + y1))
            painter.rotate(180.0)
            font = self._key_font if len(spec.label) <= 1 else self._key_mod_font
            text_path = QPainterPath()
            text_path.addText(0.0, 0.0, font, spec.label)
            br = text_path.boundingRect()
            if not br.isEmpty():
                painter.translate(-br.center().x(), -br.center().y())
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(legend_color)
                painter.drawPath(text_path)
            painter.restore()

    @staticmethod
    def _rounded_trapezoid_path(
        cx: float,
        cy: float,
        top_w: float,
        bot_w: float,
        h: float,
        radius: float,
    ) -> QPainterPath:
        """Build a smooth perspective-matched rounded trapezoid cushion path."""
        verts = (
            QPointF(cx - top_w * 0.5, cy - h * 0.5),
            QPointF(cx + top_w * 0.5, cy - h * 0.5),
            QPointF(cx + bot_w * 0.5, cy + h * 0.5),
            QPointF(cx - bot_w * 0.5, cy + h * 0.5),
        )
        r = max(2.0, min(radius, top_w * 0.42, bot_w * 0.42, h * 0.42))
        kappa = 0.5523
        path = QPainterPath()
        n = len(verts)
        for i in range(n):
            prev_v = verts[(i - 1) % n]
            curr_v = verts[i]
            next_v = verts[(i + 1) % n]

            in_dx, in_dy = prev_v.x() - curr_v.x(), prev_v.y() - curr_v.y()
            in_len = max(1e-6, math.hypot(in_dx, in_dy))
            in_ux, in_uy = in_dx / in_len, in_dy / in_len

            out_dx, out_dy = next_v.x() - curr_v.x(), next_v.y() - curr_v.y()
            out_len = max(1e-6, math.hypot(out_dx, out_dy))
            out_ux, out_uy = out_dx / out_len, out_dy / out_len

            p_in = QPointF(curr_v.x() + in_ux * r, curr_v.y() + in_uy * r)
            p_out = QPointF(curr_v.x() + out_ux * r, curr_v.y() + out_uy * r)
            c1 = QPointF(curr_v.x() + in_ux * r * (1.0 - kappa), curr_v.y() + in_uy * r * (1.0 - kappa))
            c2 = QPointF(curr_v.x() + out_ux * r * (1.0 - kappa), curr_v.y() + out_uy * r * (1.0 - kappa))

            if i == 0:
                path.moveTo(p_in)
            else:
                path.lineTo(p_in)
            path.cubicTo(c1, c2, p_out)
        path.closeSubpath()
        return path

    def _draw_mousepad(
        self,
        painter: QPainter,
        state: ShibaV2State,
        desc: SkinDescriptor,
        outline_ink: QColor,
    ) -> None:
        """Draw stationary kawaii perspective mousepad cushion under the sliding wireless mouse."""
        layout = state.layout
        cx = layout.mouse_base_cx
        cy = layout.mouse_base_cy + 1.5
        top_w, bot_w, h = 64.0, 72.0, 54.0
        corner_r = 13.0
        lip_h = 4.0

        mat_col = QColor(desc.mousepad_color)
        if not mat_col.isValid():
            mat_col = QColor("#8B6B55")
        trim_col = QColor(desc.mousepad_trim_color)
        if not trim_col.isValid():
            trim_col = QColor("#F3E3D0")

        painter.save()

        # 1. 3D bottom cushion lip (4.0px edge lip)
        lip_path = self._rounded_trapezoid_path(cx, cy + lip_h, top_w, bot_w, h, corner_r)
        painter.setPen(
            QPen(outline_ink, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        )
        painter.setBrush(mat_col.darker(132))
        painter.drawPath(lip_path)

        # 2. Rich mid-tone mat surface (contrasts against cream mouse AND light/dark desktop windows)
        top_path = self._rounded_trapezoid_path(cx, cy, top_w, bot_w, h, corner_r)
        mat_grad = QLinearGradient(cx, cy - h * 0.5, cx, cy + h * 0.5)
        mat_grad.setColorAt(0.0, mat_col.lighter(108))
        mat_grad.setColorAt(1.0, mat_col.darker(106))
        painter.setBrush(QBrush(mat_grad))
        painter.drawPath(top_path)

        # 3. Subtle inner stitched dashed trim border
        stitch_path = self._rounded_trapezoid_path(cx, cy, top_w - 8.2, bot_w - 8.2, h - 8.2, corner_r - 3.8)
        stitch_pen = QPen(
            QColor(trim_col.red(), trim_col.green(), trim_col.blue(), 195),
            1.25,
            Qt.PenStyle.CustomDashLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        stitch_pen.setDashPattern([3.0, 3.4])
        painter.setPen(stitch_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(stitch_path)

        # 4. Tiny cute outer-corner paw accent when unobstructed by the sliding mouse
        outer_sign = -1.0 if layout.mouse_side == "left" else 1.0
        ax = cx + outer_sign * 24.0
        ay = cy + 16.2
        mx, my = state.current_mouse_center()
        if abs(mx - ax) > 19.5 or abs(my - ay) > 21.5:
            painter.save()
            painter.translate(ax, ay)
            painter.rotate(outer_sign * 16.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(trim_col.red(), trim_col.green(), trim_col.blue(), 215))
            painter.drawEllipse(QPointF(0.0, 1.1), 2.2, 1.75)
            for tx, ty in ((-2.1, -1.4), (0.0, -2.0), (2.1, -1.4)):
                painter.drawEllipse(QPointF(tx, ty), 0.95, 0.95)
            painter.restore()

        painter.restore()

    def _draw_mouse(
        self,
        painter: QPainter,
        state: ShibaV2State,
        desc: SkinDescriptor,
        outline_ink: QColor,
    ) -> None:
        """Draw plump cartoon wireless mouse gliding smoothly atop the desk mousepad."""
        mx, my = state.current_mouse_center()
        w, h = 32.0, 42.0
        is_xmas = desc.keyboard_theme == "christmas"

        painter.save()
        base_rect = QRectF(mx - w * 0.5, my - h * 0.5 + 3.0, w, h)
        painter.setPen(QPen(outline_ink, 2.4))
        painter.setBrush(QColor("#D9CCB8"))
        painter.drawRoundedRect(base_rect, 15.0, 16.0)

        body_rect = QRectF(mx - w * 0.5, my - h * 0.5, w, h)
        painter.setBrush(QColor("#FFFBF4"))
        painter.drawRoundedRect(body_rect, 15.0, 16.0)

        # Mouse faces the character (rotated 180°): rear palm dome is at TOP under the character's paw,
        # while front click buttons & scroll wheel sit at BOTTOM facing forward toward the viewer!
        click_highlight = QColor("#E34B40") if is_xmas else QColor("#FFB638")
        if state.mouse_left_down:
            # Character's left-click button is on the viewer's RIGHT half of the front (lower) mouse body
            lp = QPainterPath()
            lp.moveTo(mx + 0.5, my + h * 0.5 - 1.5)
            lp.cubicTo(mx + 13.0, my + h * 0.5 - 1.5, mx + 14.8, my + 9.0, mx + 14.8, my + 1.5)
            lp.lineTo(mx + 0.5, my + 1.5)
            lp.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(click_highlight)
            painter.drawPath(lp)

        if state.mouse_right_down:
            # Character's right-click button is on the viewer's LEFT half of the front (lower) mouse body
            rp = QPainterPath()
            rp.moveTo(mx - 0.5, my + h * 0.5 - 1.5)
            rp.cubicTo(mx - 13.0, my + h * 0.5 - 1.5, mx - 14.8, my + 9.0, mx - 14.8, my + 1.5)
            rp.lineTo(mx - 0.5, my + 1.5)
            rp.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(click_highlight)
            painter.drawPath(rp)

        painter.setPen(QPen(outline_ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(mx - 14.2, my + 1.5), QPointF(mx + 14.2, my + 1.5))
        painter.drawLine(QPointF(mx, my + 1.5), QPointF(mx, my + h * 0.5 - 1.8))

        if is_xmas:
            wheel_col = QColor("#FFD046") if (state.wheel_pulse > 0.1 or state.mouse_middle_down) else QColor("#CC3B32")
        else:
            wheel_col = QColor("#FF9100") if (state.wheel_pulse > 0.1 or state.mouse_middle_down) else QColor("#6E5D4F")
        wheel_off = 1.4 * state.wheel_dir * state.wheel_pulse
        painter.setPen(QPen(outline_ink, 1.2))
        painter.setBrush(wheel_col)
        painter.drawRoundedRect(QRectF(mx - 2.6, my + 5.7 + wheel_off, 5.2, 8.8), 2.4, 2.4)
        painter.restore()

    @staticmethod
    def _body_transform_point(rig: SkinRig, state: ShibaV2State, x: float, y: float) -> tuple[float, float]:
        """Apply the exact same pivot + bob + lean transform used by _draw_skin_body so shoulders stay locked."""
        rad = math.radians(state.body_lean_deg)
        c, s = math.cos(rad), math.sin(rad)
        dx = x - rig.pivot_x
        dy = y - rig.pivot_y
        return (
            rig.pivot_x + dx * c - dy * s,
            rig.pivot_y + state.body_bob + dx * s + dy * c,
        )

    def _draw_articulated_sleeve_arms(
        self,
        painter: QPainter,
        state: ShibaV2State,
        desc: SkinDescriptor,
        rig: SkinRig,
        outline_ink: QColor,
    ) -> None:
        """Draw continuous bending Shoulder -> Sleeve -> Cuff -> Chibi Hand arms, plus foreground collar/puff cap."""
        lsx, lsy = self._body_transform_point(rig, state, rig.left_shoulder_x, rig.left_shoulder_y)
        rsx, rsy = self._body_transform_point(rig, state, rig.right_shoulder_x, rig.right_shoulder_y)

        self._draw_one_articulated_arm(
            painter,
            state.left_paw,
            lsx,
            lsy,
            out_sign=-1.0,
            desc=desc,
            rig=rig,
            outline_ink=outline_ink,
        )
        self._draw_one_articulated_arm(
            painter,
            state.right_paw,
            rsx,
            rsy,
            out_sign=1.0,
            desc=desc,
            rig=rig,
            outline_ink=outline_ink,
        )

        # Draw optional collar / puff-sleeve / front-hair overlay locked to body so arm emerges from inside fabric!
        if desc.shoulder_overlay_asset:
            ov_pix = self._get_pixmap(desc.shoulder_overlay_asset, desc.assets_dir)
            if ov_pix is not None:
                painter.save()
                painter.translate(rig.pivot_x, rig.pivot_y + state.body_bob)
                painter.rotate(state.body_lean_deg)
                painter.translate(-rig.pivot_x, -rig.pivot_y)
                dest_rect = QRectF(rig.shiba_x, rig.shiba_y, rig.shiba_w, rig.shiba_h)
                painter.drawPixmap(dest_rect, ov_pix, QRectF(ov_pix.rect()))
                painter.restore()

    def _draw_one_articulated_arm(
        self,
        painter: QPainter,
        paw: ShortPawState,
        sx: float,
        sy: float,
        *,
        out_sign: float,
        desc: SkinDescriptor,
        rig: SkinRig,
        outline_ink: QColor,
    ) -> None:
        style = desc.arm_style or {}
        scale = rig.paw_scale

        # Palm center moves slightly higher when raised; impact squashes on slap
        slap_squash = paw.slap_timer > 0.04
        px = paw.palm_x
        py = paw.palm_y - (4.5 if paw.raised else 0.0)

        # Compute natural quadratic Bezier spine from shoulder S -> bent elbow E -> wrist W
        dx_sp = px - sx
        dy_sp = py - sy
        dist_sp = max(24.0, math.hypot(dx_sp, dy_sp))

        # Place wrist joint W slightly back from palm center along shoulder->palm direction
        wrist_back = 10.5 * scale
        ux_sp = dx_sp / dist_sp
        uy_sp = dy_sp / dist_sp
        wx = px - ux_sp * wrist_back
        wy = py - uy_sp * wrist_back

        mx = 0.5 * (sx + wx)
        my = 0.5 * (sy + wy)

        # Dynamic chibi elbow bow: bows outward more when hand is close or lifted, straightens slightly when reaching
        bend_base = float(style.get("elbow_bend", 14.0))
        bend_out = max(6.5, min(20.0, bend_base + (58.0 - dist_sp) * 0.16))
        if paw.raised:
            bend_out += 3.5
            bend_y = -6.0
        elif slap_squash:
            bend_out += 1.5
            bend_y = 2.2
        else:
            bend_y = -1.2

        ex = mx + out_sign * bend_out
        ey = my + bend_y

        # Sample smooth spine B(t) and build organic tapered sleeve tube L(t), R(t)
        r_shoulder = float(style.get("shoulder_radius", 9.6)) * scale
        r_mid = float(style.get("mid_radius", 11.2)) * scale
        r_wrist = float(style.get("wrist_radius", 8.8)) * scale
        samples = 18
        spine: list[tuple[float, float]] = []
        left_pts: list[QPointF] = []
        right_pts: list[QPointF] = []

        for i in range(samples + 1):
            t = i / samples
            mt = 1.0 - t
            bx = mt * mt * sx + 2.0 * mt * t * ex + t * t * wx
            by = mt * mt * sy + 2.0 * mt * t * ey + t * t * wy
            tx = 2.0 * mt * (ex - sx) + 2.0 * t * (wx - ex)
            ty = 2.0 * mt * (ey - sy) + 2.0 * t * (wy - ey)
            tlen = max(1e-5, math.hypot(tx, ty))
            nx = -ty / tlen
            ny = tx / tlen

            # Smooth width profile: shoulder -> gentle mid-sleeve puff -> wrist
            puff = math.sin(t * math.pi)
            base_r = r_shoulder * (1.0 - t) + r_wrist * t
            rad = base_r + (r_mid - 0.5 * (r_shoulder + r_wrist)) * (puff ** 0.85)
            spine.append((bx, by))
            left_pts.append(QPointF(bx + nx * rad, by + ny * rad))
            right_pts.append(QPointF(bx - nx * rad, by - ny * rad))

        # Closed sleeve polygon path
        sleeve_path = QPainterPath()
        sleeve_path.moveTo(left_pts[0])
        for pt in left_pts[1:]:
            sleeve_path.lineTo(pt)
        for pt in reversed(right_pts):
            sleeve_path.lineTo(pt)
        sleeve_path.closeSubpath()

        upper_col = QColor(str(style.get("upper_color", "#FFF8EE")))
        lower_col = QColor(str(style.get("lower_color", style.get("upper_color", "#FFF8EE"))))
        split_t = float(style.get("split_t", 1.0))
        bare_forearm = bool(style.get("bare_forearm", False))

        # 1. Fill continuous sleeve body with soft shading & optional two-tone color split
        painter.save()
        painter.setClipPath(sleeve_path)

        # Cross-arm soft anime shading gradient (bright on outer side, subtle warm shade on inner side)
        grad_x0 = mx + out_sign * 14.0
        grad_x1 = mx - out_sign * 14.0
        upper_grad = QLinearGradient(grad_x0, sy, grad_x1, wy)
        upper_grad.setColorAt(0.0, upper_col.lighter(103))
        upper_grad.setColorAt(0.7, upper_col)
        upper_grad.setColorAt(1.0, upper_col.darker(111 if not bare_forearm else 107))
        painter.fillPath(sleeve_path, QBrush(upper_grad))

        if 0.05 < split_t < 0.95 and lower_col != upper_col:
            split_idx = max(1, min(samples - 1, int(round(split_t * samples))))
            lower_poly = QPainterPath()
            lower_poly.moveTo(left_pts[split_idx])
            for pt in left_pts[split_idx + 1 :]:
                lower_poly.lineTo(pt)
            for pt in reversed(right_pts[split_idx:]):
                lower_poly.lineTo(pt)
            lower_poly.closeSubpath()

            lower_grad = QLinearGradient(grad_x0, spine[split_idx][1], grad_x1, wy)
            lower_grad.setColorAt(0.0, lower_col.lighter(106))
            lower_grad.setColorAt(0.7, lower_col)
            lower_grad.setColorAt(1.0, lower_col.darker(114))
            painter.fillPath(lower_poly, QBrush(lower_grad))

            # Crisp hand-drawn seam line between upper sleeve & lower sleeve
            painter.setPen(QPen(outline_ink, 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(left_pts[split_idx], right_pts[split_idx])

        painter.restore()

        # 2. Continuous dark-brown ink contour along both sides of the arm (open at shoulder cap so it blends seamlessly!)
        outline_pen = QPen(outline_ink, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(outline_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for edge in (left_pts, right_pts):
            ep = QPainterPath()
            ep.moveTo(edge[0])
            for pt in edge[1:]:
                ep.lineTo(pt)
            painter.drawPath(ep)

        # 3. Wrist cuff & chubby chibi anime hand aligned seamlessly to forearm arrival tangent!
        end_tx = wx - ex
        end_ty = wy - ey
        raw_angle = -math.degrees(math.atan2(end_tx, max(8.0, end_ty)))
        hand_angle = max(-38.0, min(38.0, raw_angle * 0.78))
        if paw.raised:
            hand_angle += -out_sign * 10.0

        cuff_main = QColor(str(style.get("cuff_main", "#314868")))
        cuff_trim = QColor(str(style.get("cuff_trim", "#FFFBF2")))
        accent_bow = QColor(str(style.get("accent_bow", "#F4A63A")))
        frilly = bool(style.get("frilly", True))

        painter.save()
        painter.translate(wx, wy)
        painter.rotate(hand_angle)

        hand_sx = (1.13 if slap_squash else 1.0) * scale
        hand_sy = (0.87 if slap_squash else (0.94 if paw.raised else 1.0)) * scale

        # 3A. Cute chubby Nendoroid-style anime hand emerging directly from wrist cuff
        painter.save()
        painter.scale(hand_sx, hand_sy)
        hand_path = QPainterPath()
        if not paw.raised:
            hand_path.moveTo(-8.5, 1.0)
            hand_path.cubicTo(-12.2, 6.2, -11.4, 15.8, -5.2, 18.2)
            hand_path.cubicTo(-1.0, 19.6, 4.8, 19.3, 8.2, 17.2)
            hand_path.cubicTo(12.8, 14.0, 12.2, 5.4, 8.4, 1.0)
            hand_path.closeSubpath()
        else:
            hand_path.moveTo(-8.2, 0.5)
            hand_path.cubicTo(-11.8, 5.0, -10.8, 14.2, -4.8, 16.6)
            hand_path.cubicTo(-0.5, 18.0, 5.0, 17.5, 8.4, 15.0)
            hand_path.cubicTo(12.6, 11.8, 11.8, 4.4, 8.2, 0.5)
            hand_path.closeSubpath()

        skin_grad = QLinearGradient(0.0, 0.0, 0.0, 19.0)
        skin_grad.setColorAt(0.0, QColor("#FFF4E8"))
        skin_grad.setColorAt(1.0, QColor("#FDDCC4"))
        painter.setPen(QPen(outline_ink, 2.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(QBrush(skin_grad))
        painter.drawPath(hand_path)

        # Soft rosy fingertip blush
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 166, 150, 130))
        painter.drawEllipse(QPointF(0.0, 13.8 if not paw.raised else 12.0), 6.2, 2.6)

        # Two delicate anime finger dimple ticks
        painter.setPen(
            QPen(QColor(outline_ink.red(), outline_ink.green(), outline_ink.blue(), 175), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        fy = 14.2 if not paw.raised else 12.2
        painter.drawLine(QPointF(-3.1, fy), QPointF(-2.8, fy + 2.9))
        painter.drawLine(QPointF(2.8, fy), QPointF(2.5, fy + 2.9))
        painter.restore()

        # 3B. Wrist cuff overlapping sleeve end (-5..+4) so sleeve -> cuff -> hand has ZERO gap!
        painter.save()
        painter.scale(scale, scale)
        cw = max(10.0, r_wrist / scale + 1.6)
        if frilly:
            # Scalloped lace frill rim right at the hand join
            frill = QPainterPath()
            frill.moveTo(-cw - 1.2, 2.4)
            scallops = 4
            step_x = (2.0 * (cw + 1.2)) / scallops
            for idx in range(scallops):
                xs = -cw - 1.2 + idx * step_x
                frill.quadTo(xs + step_x * 0.5, 6.8, xs + step_x, 2.4)
            frill.lineTo(cw + 0.6, -2.5)
            frill.lineTo(-cw - 0.6, -2.5)
            frill.closeSubpath()
            painter.setPen(QPen(outline_ink, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(cuff_trim)
            painter.drawPath(frill)

            # Main cuff band slightly above frill
            band_rect = QRectF(-cw - 0.5, -6.2, (cw + 0.5) * 2.0, 6.4)
            painter.setPen(QPen(outline_ink, 2.0))
            painter.setBrush(cuff_main)
            painter.drawRoundedRect(band_rect, 3.0, 3.0)

            # Tiny cute signature ribbon bow on the cuff
            painter.setPen(QPen(outline_ink, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(accent_bow)
            lw = QPainterPath()
            lw.moveTo(0.0, -2.5)
            lw.cubicTo(-4.8, -5.8, -5.2, 0.2, 0.0, -1.3)
            rw = QPainterPath()
            rw.moveTo(0.0, -2.5)
            rw.cubicTo(4.8, -5.8, 5.2, 0.2, 0.0, -1.3)
            painter.drawPath(lw)
            painter.drawPath(rw)
            painter.drawEllipse(QPointF(0.0, -2.0), 1.5, 1.5)
        else:
            # Varsity ribbed cuff band (e.g. Shiba schoolgirl jacket)
            band_rect = QRectF(-cw - 0.8, -4.6, (cw + 0.8) * 2.0, 7.6)
            painter.setPen(QPen(outline_ink, 2.0))
            painter.setBrush(cuff_trim)
            painter.drawRoundedRect(band_rect, 3.4, 3.4)
            painter.setPen(QPen(accent_bow, 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(-cw + 0.8, -0.8), QPointF(cw - 0.8, -0.8))
        painter.restore()

        painter.restore()

        # 4. Cute comic palm-slap burst lines ('啪!' tactile feedback on impact!)
        if paw.slap_timer > 0.03:
            painter.save()
            alpha = int(235 * min(1.0, paw.slap_timer / 0.11))
            painter.setPen(QPen(QColor(255, 174, 42, alpha), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for deg, r0, r1 in ((-145, 16.0, 23.0), (-90, 14.0, 21.0), (-35, 16.0, 23.0)):
                rad = math.radians(deg)
                painter.drawLine(
                    QPointF(px + math.cos(rad) * r0, py + math.sin(rad) * r0 - 3.0),
                    QPointF(px + math.cos(rad) * r1, py + math.sin(rad) * r1 - 3.0),
                )
            painter.restore()

    def _draw_short_paws(
        self,
        painter: QPainter,
        state: ShibaV2State,
        desc: SkinDescriptor,
        rig: SkinRig,
    ) -> None:
        bob = state.body_bob * 0.75
        self._draw_one_short_paw(
            painter,
            state.left_paw,
            rig.left_wrist_x,
            rig.left_wrist_y + bob,
            desc=desc,
            paw_scale=rig.paw_scale,
        )
        self._draw_one_short_paw(
            painter,
            state.right_paw,
            rig.right_wrist_x,
            rig.right_wrist_y + bob,
            desc=desc,
            paw_scale=rig.paw_scale,
        )

    def _draw_one_short_paw(
        self,
        painter: QPainter,
        paw: ShortPawState,
        wx: float,
        wy: float,
        desc: SkinDescriptor,
        paw_scale: float = 1.0,
    ) -> None:
        px, py = paw.palm_x, paw.palm_y
        dx = px - wx
        dy = max(14.0, py - wy)
        dist = math.hypot(dx, dy)

        angle_deg = max(-35.0, min(35.0, -math.degrees(math.atan2(dx, dy))))

        pix_file = desc.paw_up_asset if paw.raised else desc.paw_down_asset
        pix = self._get_pixmap(pix_file, desc.assets_dir)
        if pix is None:
            return

        # Strict short-paw proportions (never stretches long!) + palm-slap impact squash!
        len_scale = max(0.86, min(1.16, dist / 35.0))
        if paw.slap_timer > 0.04:
            squash_x = 1.18
            squash_y = 0.84 * len_scale
        else:
            squash_x = 1.0
            squash_y = len_scale

        draw_w = 48.0 * paw_scale * squash_x
        draw_h = 51.0 * paw_scale * squash_y
        palm_anchor_x = 0.5 * draw_w
        palm_anchor_y = 0.68 * draw_h

        painter.save()
        painter.translate(px, py)
        painter.rotate(angle_deg)
        painter.drawPixmap(
            QRectF(-palm_anchor_x, -palm_anchor_y, draw_w, draw_h),
            pix,
            QRectF(pix.rect()),
        )
        painter.restore()

        # Cute comic palm-slap burst lines ('啪!' tactile feedback on impact!)
        if paw.slap_timer > 0.03:
            painter.save()
            alpha = int(235 * min(1.0, paw.slap_timer / 0.11))
            painter.setPen(QPen(QColor(255, 174, 42, alpha), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for deg, r0, r1 in ((-145, 18.0, 25.0), (-90, 16.0, 23.0), (-35, 18.0, 25.0)):
                rad = math.radians(deg)
                painter.drawLine(
                    QPointF(px + math.cos(rad) * r0, py + math.sin(rad) * r0 - 4.0),
                    QPointF(px + math.cos(rad) * r1, py + math.sin(rad) * r1 - 4.0),
                )
            painter.restore()

    def _draw_sweats(self, painter: QPainter, sweats: list[SweatDrop], outline_ink: QColor) -> None:
        if not sweats:
            return
        painter.save()
        for s in sweats:
            alpha = int(255 * max(0.0, 1.0 - (s.age / s.duration) ** 1.6))
            painter.save()
            painter.translate(s.x, s.y)
            painter.scale(s.scale, s.scale)
            drop = QPainterPath()
            drop.moveTo(0.0, -7.0)
            drop.cubicTo(5.0, -1.0, 5.0, 5.5, 0.0, 6.0)
            drop.cubicTo(-5.0, 5.5, -5.0, -1.0, 0.0, -7.0)
            drop.closeSubpath()
            pen_col = QColor(outline_ink.red(), outline_ink.green(), outline_ink.blue(), alpha)
            painter.setPen(QPen(pen_col, 1.6))
            painter.setBrush(QColor(115, 206, 255, alpha))
            painter.drawPath(drop)
            painter.restore()
        painter.restore()

    def _draw_hearts(self, painter: QPainter, hearts: list[FloatingHeart], outline_ink: QColor) -> None:
        if not hearts:
            return
        painter.save()
        for h in hearts:
            alpha = int(255 * max(0.0, 1.0 - (h.age / h.duration) ** 1.4))
            painter.save()
            painter.translate(h.x, h.y)
            painter.scale(h.scale, h.scale)
            heart = QPainterPath()
            heart.moveTo(0.0, 5.5)
            heart.cubicTo(-8.5, -0.5, -8.0, -7.5, -3.5, -7.5)
            heart.cubicTo(-1.0, -7.5, 0.0, -5.0, 0.0, -4.0)
            heart.cubicTo(0.0, -5.0, 1.0, -7.5, 3.5, -7.5)
            heart.cubicTo(8.0, -7.5, 8.5, -0.5, 0.0, 5.5)
            heart.closeSubpath()
            pen_col = QColor(outline_ink.red(), outline_ink.green(), outline_ink.blue(), alpha)
            painter.setPen(QPen(pen_col, 1.5))
            painter.setBrush(QColor(255, 122, 148, alpha))
            painter.drawPath(heart)
            painter.restore()
        painter.restore()

    def _draw_bubbles(self, painter: QPainter, bubbles: list[KeyBubble], outline_ink: QColor) -> None:
        if not bubbles:
            return
        painter.save()
        painter.setFont(self._bubble_font)
        fm = QFontMetricsF(self._bubble_font)
        for b in bubbles:
            t = b.age / b.duration
            alpha = int(248 * max(0.0, 1.0 - max(0.0, (t - 0.35) / 0.65)))
            pop_scale = 0.82 + 0.22 * min(1.0, b.age / 0.08)
            w = max(22.0, fm.horizontalAdvance(b.label) + 12.0)
            h = 19.0

            painter.save()
            painter.translate(b.x, b.y)
            painter.scale(pop_scale, pop_scale)
            rect = QRectF(-w * 0.5, -h * 0.5, w, h)
            pen_col = QColor(outline_ink.red(), outline_ink.green(), outline_ink.blue(), alpha)
            painter.setPen(QPen(pen_col, 1.8))
            painter.setBrush(QColor(255, 250, 240, alpha))
            painter.drawRoundedRect(rect, 5.5, 5.5)
            painter.setPen(QColor(46, 32, 22, alpha))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, b.label)
            painter.restore()
        painter.restore()

    def _draw_apm_badge(self, painter: QPainter, state: ShibaV2State) -> None:
        painter.save()
        painter.setFont(self._hud_font)
        text = f"APM {int(round(state.apm))} · {state.today_key_count:,}"
        fm = QFontMetricsF(self._hud_font)
        pill_w = fm.horizontalAdvance(text) + 20.0
        pill_h = 20.0
        x = BASE_WIDTH - pill_w - 8.0
        y = 8.0

        painter.setPen(QPen(QColor(255, 245, 225, 110), 1.1))
        painter.setBrush(QColor(28, 22, 18, 168))
        painter.drawRoundedRect(QRectF(x, y, pill_w, pill_h), 10.0, 10.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FF7043") if state.rush_level >= 0.55 else QColor("#FFCA28"))
        painter.drawEllipse(QPointF(x + 8.5, y + pill_h * 0.5), 2.8, 2.8)

        painter.setPen(QColor("#FFF8EE"))
        painter.drawText(
            QRectF(x + 13.5, y, pill_w - 16.0, pill_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
        painter.restore()
