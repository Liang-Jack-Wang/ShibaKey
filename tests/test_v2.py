"""Unit tests for ShibaKey V2: right-hand mouse default, SKIN_REGISTRY + custom skin packs, short paws, transparency."""

from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from core import desk_layout
from core.config import ShibaV2Config, load_config, save_config
from core.desk_layout import (
    BASE_HEIGHT,
    BASE_WIDTH,
    SKIN_REGISTRY,
    build_desk_layout,
    discover_custom_skins,
    get_skin_rig,
    refresh_skins,
    resolve_skin_descriptor,
)
from core.input_listener import KeyInputEvent, MouseInputEvent
from core.pet_window import ShibaV2Window, clamp_window_position
from core.shiba_renderer import ShibaV2Renderer
from core.shiba_state import ShibaV2State

_APP = QApplication.instance() or QApplication([])
ASSETS = ROOT_DIR / "assets"


def make_skin_pack(skins_dir: Path, skin_id: str, *, snack: bool = False, complete: bool = True, **extra) -> Path:
    """Create skins/<skin_id>/skin.json using the red classic sprites as stand-in artwork."""
    pack = skins_dir / skin_id
    pack.mkdir(parents=True, exist_ok=True)
    files = {
        "body_happy.png": "body_happy_red.png",
        "body_eyeless.png": "body_eyeless_red.png",
        "paw_down.png": "paw_down_red.png",
        "paw_up.png": "paw_up_red.png",
        "tail.png": "tail_red.png",
    }
    if snack:
        files["body_snack.png"] = "body_eyeless_red.png"
    for dst, src in files.items():
        if not complete and dst == "paw_up.png":
            continue
        shutil.copyfile(ASSETS / src, pack / dst)
    meta = {
        "label": f"自定义 · {skin_id}",
        "coat": "red",
        "ink_color": "#223344",
        "assets": {
            "body_happy": "body_happy.png",
            "body_eyeless": "body_eyeless.png",
            "paw_down": "paw_down.png",
            "paw_up": "paw_up.png",
            "tail": "tail.png",
            **({"body_snack": "body_snack.png"} if snack else {}),
        },
        **extra,
    }
    (pack / "skin.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return pack


def render_image(renderer: ShibaV2Renderer, state: ShibaV2State, opacity: float = 1.0) -> QImage:
    img = QImage(int(BASE_WIDTH), int(BASE_HEIGHT), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    renderer.render(p, state, scale=1.0, opacity=opacity)
    p.end()
    return img


class ShibaV2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(refresh_skins)  # always restore the real skins/ folder state

    def test_defaults_classic_red_right_hand_and_shiba2_is_gone(self) -> None:
        cfg = ShibaV2Config()
        self.assertEqual(cfg.skin, "classic_red")
        self.assertEqual(cfg.mouse_hand, "right")
        self.assertEqual(cfg.viewer_mouse_side, "left")
        self.assertFalse(cfg.show_apm)

        bad = ShibaV2Config(skin="nonexistent", coat="purple", mouse_hand="middle", scale=9.0).sanitized()
        self.assertEqual(bad.skin, "classic_red")
        self.assertEqual(bad.coat, "red")
        self.assertEqual(bad.mouse_hand, "right")
        self.assertEqual(bad.scale, 1.5)

        self.assertNotIn("shiba2", SKIN_REGISTRY)
        self.assertEqual(ShibaV2Config(skin="shiba2", coat="black").sanitized().skin, "classic_red")
        self.assertEqual(resolve_skin_descriptor("shiba2").id, "classic_red")
        self.assertFalse((ROOT_DIR / "build_shiba2_assets.py").exists())
        self.assertEqual(list(ASSETS.glob("shiba2_*")), [])

        with tempfile.TemporaryDirectory() as tmp:
            # A config.json saved by an older build with skin="shiba2" falls back cleanly.
            old = Path(tmp) / "old.json"
            old.write_text(json.dumps({"skin": "shiba2", "coat": "black", "mouse_hand": "left"}), encoding="utf-8")
            loaded_old = load_config(old)
            self.assertEqual(loaded_old.skin, "classic_red")
            self.assertEqual(loaded_old.coat, "red")
            self.assertEqual(loaded_old.mouse_hand, "left")

            # Legacy config (no skin/mouse_hand, old mouse_side) keeps its coat and gets the right-hand default.
            legacy = Path(tmp) / "legacy.json"
            legacy.write_text(json.dumps({"coat": "black", "mouse_side": "right"}), encoding="utf-8")
            loaded_legacy = load_config(legacy)
            self.assertEqual(loaded_legacy.skin, "classic")
            self.assertEqual(loaded_legacy.coat, "black")
            self.assertEqual(loaded_legacy.mouse_hand, "right")
            self.assertEqual(loaded_legacy.viewer_mouse_side, "left")

    def test_right_hand_default_mouse_on_viewer_left_keyboard_right_shiba_center(self) -> None:
        rig = get_skin_rig("classic_red")
        right = build_desk_layout(mouse_hand="right")
        self.assertEqual(right.mouse_side, "left")
        self.assertLess(right.mouse_base_cx, rig.pet_head_cx)
        self.assertGreater(right.kb_center_x, rig.pet_head_cx)

        left = build_desk_layout(mouse_hand="left")
        self.assertEqual(left.mouse_side, "right")
        self.assertLess(left.kb_center_x, rig.pet_head_cx)
        self.assertGreater(left.mouse_base_cx, rig.pet_head_cx)

        # Default state: clicking uses the viewer-left paw (Shiba's right hand); typing uses the viewer-right paw.
        st = ShibaV2State(ShibaV2Config(), today_iso="2026-11-27")
        self.assertEqual(st.layout.mouse_side, "left")
        st.process_input_events([MouseInputEvent(left_down=True)])
        self.assertGreater(st.left_paw.slap_timer, 0.08)
        self.assertEqual(st.right_paw.slap_timer, 0.0)
        st2 = ShibaV2State(ShibaV2Config(), today_iso="2026-11-27")
        st2.process_input_events([KeyInputEvent("J", True)])
        self.assertGreater(st2.right_paw.slap_timer, 0.08)
        self.assertEqual(st2.left_paw.slap_timer, 0.0)

        # Left-hand mode mirrors everything.
        stl = ShibaV2State(ShibaV2Config(mouse_hand="left"), today_iso="2026-11-27")
        self.assertEqual(stl.layout.mouse_side, "right")
        stl.process_input_events([MouseInputEvent(left_down=True)])
        self.assertGreater(stl.right_paw.slap_timer, 0.08)
        stl2 = ShibaV2State(ShibaV2Config(mouse_hand="left"), today_iso="2026-11-27")
        stl2.process_input_events([KeyInputEvent("F", True)])
        self.assertGreater(stl2.left_paw.slap_timer, 0.08)

    def test_keyboard_faces_character_180_degree_layout(self) -> None:
        for hand in ("right", "left"):
            layout = build_desk_layout(mouse_hand=hand)
            # Spacebar & bottom modifiers face the character (top row closest to character body)
            self.assertEqual(layout.keys["SPACE"].row, 0)
            self.assertEqual(layout.keys["ESC"].row, 4)
            self.assertLess(layout.keys["SPACE"].cy, layout.keys["F"].cy)
            self.assertLess(layout.keys["F"].cy, layout.keys["ESC"].cy)
            # Character's left-hand keys (Esc/Q/A/LShift) sit on viewer's RIGHT; right-hand keys (Bksp/Enter/P) on viewer's LEFT
            self.assertGreater(layout.keys["ESC"].cx, layout.keys["BACK"].cx)
            self.assertGreater(layout.keys["Q"].cx, layout.keys["P"].cx)
            self.assertGreater(layout.keys["A"].cx, layout.keys["ENTER"].cx)
            self.assertGreater(layout.keys["LSHIFT"].cx, layout.keys["DELETE"].cx)

    def test_short_paw_reach_bounds_all_skins_and_hands(self) -> None:
        for skin, coat in (("classic_red", "red"), ("classic", "black"), ("classic", "white")):
            for hand in ("right", "left"):
                state = ShibaV2State(ShibaV2Config(skin=skin, coat=coat, mouse_hand=hand), today_iso="2026-11-27")
                rig = state.rig
                for code in ("ESC", "1", "Q", "SPACE", "ENTER", "BACK", "RIGHT"):
                    state.process_input_events([KeyInputEvent(code, True), KeyInputEvent(code, False)])
                    state.step(0.016)
                    ldist = math.hypot(state.left_paw.palm_x - rig.left_wrist_x, state.left_paw.palm_y - rig.left_wrist_y)
                    rdist = math.hypot(state.right_paw.palm_x - rig.right_wrist_x, state.right_paw.palm_y - rig.right_wrist_y)
                    self.assertLessEqual(ldist, 62.0)
                    self.assertLessEqual(rdist, 62.0)

    def test_rush_and_petting_modes(self) -> None:
        state = ShibaV2State(ShibaV2Config(), today_iso="2026-11-27")
        self.assertFalse(state.idle_snacking)  # built-in skins have no snack pose
        burst = ("A", "S", "D", "F", "J", "K", "L", "SPACE")
        for i in range(22):
            k = burst[i % len(burst)]
            state.process_input_events([KeyInputEvent(k, True), KeyInputEvent(k, False)])
            for _ in range(4):
                state.step(0.016)
        self.assertGreaterEqual(state.rush_level, 0.55)  # '> <' eyes
        self.assertGreater(len(state.sweats), 0)

        for _ in range(80):
            state.step(0.05)
        cx, cy = state.rig.pet_head_cx, state.rig.pet_head_cy
        state.update_cursor(0.5, 0.35, cx - 20.0, cy, dt=0.016)
        for i in range(16):
            state.update_cursor(0.5, 0.35, cx + (20.0 if i % 2 == 0 else -20.0), cy, dt=0.016)
            state.step(0.04)
        self.assertGreater(state.pet_energy, 0.25)  # '^ ^' eyes
        self.assertGreater(len(state.hearts), 0)

    def test_builtin_skin_switching_in_state(self) -> None:
        state = ShibaV2State(ShibaV2Config(), today_iso="2026-11-27")
        self.assertEqual(state.skin_desc.id, "classic_red")
        for skin_id, label in (
            ("classic_black", "经典三角巾柴 · 黑柴"),
            ("classic_white", "经典三角巾柴 · 白柴"),
            ("classic_red", "经典三角巾柴 · 赤柴"),
        ):
            desc = SKIN_REGISTRY[skin_id]
            self.assertEqual(desc.label, label)
            cfg = state.config
            cfg.skin, cfg.coat = desc.config_skin, desc.coat
            state.apply_config(cfg)
            self.assertEqual(state.skin_desc.id, skin_id)
            self.assertEqual(state.rig.descriptor_id, skin_id)

    def test_custom_skin_pack_discovery_rig_and_render(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skins = Path(tmp)
            make_skin_pack(skins, "mocha", rig={"left_eye": [180.0, 90.0], "paw_scale": 0.8, "bogus": 1})
            make_skin_pack(skins, "snacker", snack=True, idle_snack=True)
            make_skin_pack(skins, "broken", complete=False)  # missing paw_up.png -> ignored
            make_skin_pack(skins, "classic_red")  # may not shadow a built-in skin
            (skins / "garbage").mkdir()
            (skins / "garbage" / "skin.json").write_text("{not json", encoding="utf-8")

            found = {d.id: d for d in discover_custom_skins(skins)}
            self.assertEqual(sorted(found), ["mocha", "snacker"])
            self.assertEqual(found["mocha"].label, "自定义 · mocha")

            ids = refresh_skins(skins)
            self.assertEqual(ids, ["mocha", "snacker"])
            self.assertIn("mocha", SKIN_REGISTRY)
            self.assertEqual(SKIN_REGISTRY["classic_red"].builtin, True)

            rig = get_skin_rig("mocha")
            self.assertEqual(rig.left_eye_x, 180.0)
            self.assertEqual(rig.left_eye_y, 90.0)
            self.assertEqual(rig.paw_scale, 0.8)
            self.assertEqual(rig.ink_color, "#223344")

            # Config accepts a registered custom skin id and sanitizes unknown ones back to classic_red.
            self.assertEqual(ShibaV2Config(skin="mocha").sanitized().skin, "mocha")

            renderer = ShibaV2Renderer()
            for skin_id in ("mocha", "snacker"):
                for hand in ("right", "left"):
                    state = ShibaV2State(ShibaV2Config(skin=skin_id, mouse_hand=hand), today_iso="2026-11-27")
                    img = render_image(renderer, state)
                    self.assertEqual(img.pixelColor(4, 4).alpha(), 0)
                    self.assertEqual(img.pixelColor(int(BASE_WIDTH) - 5, 4).alpha(), 0)
                    self.assertGreater(sum(img.pixelColor(x, y).alpha() for x in range(100, 300, 10) for y in range(40, 260, 10)), 0)

            # Optional body_snack pose gives idle snacking until activity wakes the pup.
            snack_state = ShibaV2State(ShibaV2Config(skin="snacker"), today_iso="2026-11-27")
            self.assertTrue(snack_state.idle_snacking)
            snack_state.process_input_events([KeyInputEvent("F", True)])
            self.assertFalse(snack_state.idle_snacking)

            # Deleting the pack and refreshing removes it; the skin id then resolves to classic_red.
            shutil.rmtree(skins / "mocha")
            self.assertEqual(refresh_skins(skins), ["snacker"])
            self.assertEqual(resolve_skin_descriptor("mocha").id, "classic_red")

    def test_apm_badge_always_top_right_for_both_mouse_hands(self) -> None:
        renderer = ShibaV2Renderer()
        for hand in ("right", "left"):
            with self.subTest(mouse_hand=hand):
                cfg = ShibaV2Config(mouse_hand=hand, show_apm=True, today_key_count=353)
                state = ShibaV2State(cfg, today_iso="2026-11-27")
                state.apm = 42.0
                img = render_image(renderer, state)

                top_left_alphas = [
                    img.pixelColor(x, y).alpha()
                    for x in range(8, 91)
                    for y in range(8, 29)
                ]
                self.assertEqual(max(top_left_alphas), 0)

                top_right_non_transparent = sum(
                    1
                    for x in range(int(BASE_WIDTH) - 90, int(BASE_WIDTH) - 9)
                    for y in range(8, 29)
                    if img.pixelColor(x, y).alpha() > 0
                )
                self.assertGreater(top_right_non_transparent, 0)

    def test_mousepad_renders_both_hands_with_transparent_corners(self) -> None:
        renderer = ShibaV2Renderer()
        for hand in ("right", "left"):
            with self.subTest(mouse_hand=hand):
                state = ShibaV2State(ShibaV2Config(mouse_hand=hand), today_iso="2026-11-27")
                layout = state.layout
                img = render_image(renderer, state)

                # Top corners remain 100% transparent
                self.assertEqual(img.pixelColor(4, 4).alpha(), 0)
                self.assertEqual(img.pixelColor(int(BASE_WIDTH) - 5, 4).alpha(), 0)

                # Visible mousepad pixels on both left and right sides outside the 32px-wide mouse body
                pad_left_px = img.pixelColor(int(round(layout.mouse_base_cx - 28)), int(round(layout.mouse_base_cy)))
                pad_right_px = img.pixelColor(int(round(layout.mouse_base_cx + 28)), int(round(layout.mouse_base_cy)))
                # Sample cream mouse button surface to the side of the forward-facing scroll wheel
                mouse_body_px = img.pixelColor(int(round(layout.mouse_base_cx - 7)), int(round(layout.mouse_base_cy + 10)))

                self.assertGreater(pad_left_px.alpha(), 240)
                self.assertGreater(pad_right_px.alpha(), 240)
                self.assertGreater(mouse_body_px.alpha(), 240)
                # Mousepad mid-tone mocha contrasts starkly with the cream (#FFFBF4) wireless mouse
                self.assertLess(pad_left_px.red(), mouse_body_px.red() - 60)

    def test_anime_eye_mode_normal_blink_rush_and_petting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skins = Path(tmp)
            pack = make_skin_pack(
                skins,
                "anime_girl_test",
                eye_mode="anime",
                mousepad_color="#4A627A",
                mousepad_trim_color="#EDE2CE",
                rig={
                    "shiba_x": 92.0,
                    "shiba_y": 68.0,
                    "shiba_w": 222.0,
                    "shiba_h": 242.0,
                    "left_eye": [178.0, 168.0],
                    "right_eye": [228.0, 168.0],
                    "head_tilt_deg": 0.0,
                    "eye_scale": 0.85,
                },
            )
            # Paint deterministic markers at the left eye anchor on body_normal / body_eyeless / body_happy
            # Sprite size of body_eyeless_red.png is 915x1170; canvas (178, 168) maps to sprite ((178-92)/222*915, (168-68)/242*1170)
            eyeless_img = QImage(str(pack / "body_eyeless.png")).convertToFormat(QImage.Format.Format_ARGB32)
            sx = int(round((178.0 - 92.0) / 222.0 * eyeless_img.width()))
            sy = int(round((168.0 - 68.0) / 242.0 * eyeless_img.height()))

            def _paint_spot(base: QImage, color: QColor, out_name: str) -> None:
                copy = base.copy()
                p = QPainter(copy)
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                p.fillRect(sx - 28, sy - 28, 56, 56, color)
                p.end()
                copy.save(str(pack / out_name))

            _paint_spot(eyeless_img, QColor(30, 110, 240, 255), "body_normal.png")   # Vivid blue anime iris
            _paint_spot(eyeless_img, QColor(255, 228, 208, 255), "body_eyeless.png")  # Clean warm skin (eyeless)
            _paint_spot(eyeless_img, QColor(235, 70, 130, 255), "body_happy.png")     # Rose happy marker

            refresh_skins(skins)
            desc = resolve_skin_descriptor("anime_girl_test")
            self.assertEqual(desc.eye_mode, "anime")
            self.assertEqual(desc.body_normal_asset, "body_normal.png")
            self.assertEqual(desc.mousepad_color, "#4A627A")
            self.assertEqual(desc.mousepad_trim_color, "#EDE2CE")

            renderer = ShibaV2Renderer()
            state = ShibaV2State(ShibaV2Config(skin="anime_girl_test"), today_iso="2026-11-27")
            state.body_bob = 0.0
            state.body_lean_deg = 0.0
            state.idle_smile = True  # Even with idle_smile=True, anime mode keeps full normal eyes!

            # 1. Normal idle/typing: uses body_normal.png WITHOUT dynamic dark pupil overwrite
            img_normal = render_image(renderer, state)
            px_normal = img_normal.pixelColor(178, 168)
            self.assertGreater(px_normal.blue(), 200)
            self.assertLess(px_normal.red(), 80)

            # 2. Blink (> 0.62): switches to body_eyeless.png + dynamic closed blink arc (blue iris gone)
            state.blink_amount = 0.85
            img_blink = render_image(renderer, state)
            px_blink_bg = img_blink.pixelColor(178, 162)
            self.assertGreater(px_blink_bg.red(), 220)
            self.assertLess(px_blink_bg.blue(), 225)

            # 3. Rush (>= 0.55): switches to body_eyeless.png + dynamic '> <' chevrons (blue iris gone)
            state.blink_amount = 0.0
            state.rush_level = 0.75
            img_rush = render_image(renderer, state)
            px_rush_bg = img_rush.pixelColor(178, 168)
            self.assertLess(px_rush_bg.blue(), 225)
            # Dark ink chevron pixel exists inside the eye box
            ink_pixels = sum(
                1
                for x in range(170, 186)
                for y in range(162, 175)
                if img_rush.pixelColor(x, y).red() < 90 and img_rush.pixelColor(x, y).blue() < 120
            )
            self.assertGreater(ink_pixels, 0)

            # 4. Head-petting (pet_energy > 0.25): uses body_happy.png
            state.rush_level = 0.0
            state.pet_energy = 0.65
            img_pet = render_image(renderer, state)
            px_pet = img_pet.pixelColor(178, 168)
            self.assertGreater(px_pet.red(), 200)
            self.assertLess(px_pet.green(), 110)

    def test_shipped_kemonomimi_skins_load_waist_aligned_and_render_clean(self) -> None:
        ids = refresh_skins()
        labels = {
            "squirrel_maid": "兽娘 · 松鼠娘",
            "raccoon_hat": "兽娘 · 浣熊娘",
            "honey_bear": "兽娘 · 熊娘",
            "shiba_school": "兽娘 · 柴犬娘",
        }
        renderer = ShibaV2Renderer()
        for skin_id, label in labels.items():
            with self.subTest(skin=skin_id):
                self.assertIn(skin_id, ids)
                desc = resolve_skin_descriptor(skin_id)
                self.assertEqual(desc.label, label)
                self.assertEqual(desc.eye_mode, "anime")
                self.assertEqual(desc.body_normal_asset, "body_normal.png")
                self.assertTrue(QColor(desc.mousepad_color).isValid())
                self.assertNotEqual(desc.mousepad_color, "#8B6B55")

                rig = get_skin_rig(skin_id)
                self.assertGreaterEqual(rig.shiba_y, 58.0)
                self.assertLessEqual(rig.shiba_y + rig.shiba_h, 316.0)

                for hand in ("right", "left"):
                    state = ShibaV2State(
                        ShibaV2Config(skin=skin_id, mouse_hand=hand, show_apm=True, today_key_count=642),
                        today_iso="2026-11-27",
                    )
                    state.apm = 58.0
                    for key in ("J", "SPACE"):
                        state.process_input_events([KeyInputEvent(key, True)])
                        state.step(0.016)
                    for opacity in (0.8, 1.0):
                        img = render_image(renderer, state, opacity)
                        self.assertEqual(img.pixelColor(4, 4).alpha(), 0)
                        self.assertEqual(img.pixelColor(int(BASE_WIDTH) - 5, 4).alpha(), 0)
                    self.assertGreater(
                        sum(img.pixelColor(x, y).alpha() for x in range(100, 300, 10) for y in range(60, 250, 10)), 0
                    )

    def test_kemonomimi_articulated_sleeve_arms_connected_across_poses(self) -> None:
        refresh_skins()
        renderer = ShibaV2Renderer()
        for skin_id in ("squirrel_maid", "raccoon_hat", "honey_bear", "shiba_school"):
            with self.subTest(skin=skin_id):
                desc = resolve_skin_descriptor(skin_id)
                self.assertEqual(desc.arm_mode, "sleeve_arm")
                self.assertEqual(desc.shoulder_overlay_asset, "shoulder_overlay.png")
                rig = get_skin_rig(skin_id)
                self.assertLess(rig.left_shoulder_x, rig.right_shoulder_x)
                self.assertGreater(rig.left_shoulder_y, rig.shiba_y + 100.0)

                # Render ONLY the articulated arms onto a blank transparent canvas to prove continuous shoulder->hand bridge
                for hand in ("right", "left"):
                    state = ShibaV2State(ShibaV2Config(skin=skin_id, mouse_hand=hand), today_iso="2026-11-28")
                    state.update_cursor(0.1 if hand == "right" else 0.9, 0.3)
                    for _ in range(10):
                        state.step(0.02)
                    state.process_input_events([MouseInputEvent(left_down=True), KeyInputEvent("J", True)])
                    state.step(0.02)

                    arm_img = QImage(int(BASE_WIDTH), int(BASE_HEIGHT), QImage.Format.Format_ARGB32_Premultiplied)
                    arm_img.fill(Qt.GlobalColor.transparent)
                    p = QPainter(arm_img)
                    renderer._draw_articulated_sleeve_arms(p, state, desc, rig, QColor(rig.ink_color))
                    p.end()

                    # Verify non-transparent pixels exist along shoulder -> elbow -> palm for BOTH arms
                    for side, sx, sy, paw in (
                        ("left", rig.left_shoulder_x, rig.left_shoulder_y, state.left_paw),
                        ("right", rig.right_shoulder_x, rig.right_shoulder_y, state.right_paw),
                    ):
                        # Sample across 3 bands between shoulder and palm; each band must contain opaque arm pixels
                        for frac in (0.25, 0.50, 0.78):
                            cx = int(round(sx + (paw.palm_x - sx) * frac))
                            cy = int(round(sy + (paw.palm_y - sy) * frac))
                            band_hits = sum(
                                1
                                for dx in range(-18, 19, 2)
                                for dy in range(-10, 11, 2)
                                if 0 <= cx + dx < int(BASE_WIDTH)
                                and 0 <= cy + dy < int(BASE_HEIGHT)
                                and arm_img.pixelColor(cx + dx, cy + dy).alpha() > 200
                            )
                            self.assertGreater(
                                band_hits,
                                4,
                                f"{skin_id} ({hand}) {side} arm gap at frac={frac} around ({cx},{cy})",
                            )

    def test_transparent_corners_for_all_builtin_skins_and_modes(self) -> None:
        renderer = ShibaV2Renderer()
        configs = (
            ShibaV2Config(),
            ShibaV2Config(skin="classic", coat="black", mouse_hand="left"),
            ShibaV2Config(skin="classic", coat="white", mouse_hand="right"),
        )
        for cfg in configs:
            state = ShibaV2State(cfg, today_iso="2026-11-27")
            for opacity in (0.8, 1.0):
                img = render_image(renderer, state, opacity)
                self.assertEqual(img.pixelColor(4, 4).alpha(), 0)
                self.assertEqual(img.pixelColor(int(BASE_WIDTH) - 5, 4).alpha(), 0)
            state.process_input_events([KeyInputEvent("SPACE", True)])
            state.step(0.016)
            img2 = render_image(renderer, state)
            self.assertEqual(img2.pixelColor(4, 4).alpha(), 0)
            self.assertEqual(img2.pixelColor(int(BASE_WIDTH) - 5, 4).alpha(), 0)

    def test_window_menus_skin_switching_and_custom_skin_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_path = tmp_path / "cfg.json"
            save_config(ShibaV2Config(), cfg_path)
            loaded = load_config(cfg_path)
            self.assertEqual(loaded.skin, "classic_red")
            self.assertEqual(loaded.mouse_hand, "right")
            self.assertFalse(loaded.show_apm)

            skins = tmp_path / "skins"
            skins.mkdir()
            with mock.patch.object(desk_layout, "SKINS_DIR", skins):
                refresh_skins()
                win = ShibaV2Window(loaded, config_path=cfg_path, enable_input_listener=False)
                self.addCleanup(win.close)
                self.assertAlmostEqual(win.windowOpacity(), 1.0)

                top = {a.text(): a for a in win._menu.actions() if a.text()}
                self.assertIn("切换皮肤", top)
                self.assertIn("持鼠手设置", top)
                self.assertNotIn("外设左右布局", top)

                skin_texts = [a.text() for a in top["切换皮肤"].menu().actions() if a.text()]
                for label in ("经典三角巾柴 · 赤柴", "经典三角巾柴 · 黑柴", "经典三角巾柴 · 白柴", "刷新皮肤列表"):
                    self.assertIn(label, skin_texts)
                self.assertTrue(win._skin_actions["classic_red"].isChecked())

                hand_texts = [a.text() for a in top["持鼠手设置"].menu().actions() if a.text()]
                self.assertEqual(
                    hand_texts,
                    ["柴犬右手拿鼠标（鼠标在左 · 键盘在右，默认）", "柴犬左手拿鼠标（键盘在左 · 鼠标在右）"],
                )
                self.assertTrue(win._hand_actions["right"].isChecked())

                win._select_skin_descriptor("classic_black")
                self.assertEqual(win._config.skin, "classic")
                self.assertEqual(win._config.coat, "black")
                self.assertEqual(win._state.skin_desc.id, "classic_black")
                win._select_skin_descriptor("classic_white")
                self.assertEqual(win._state.skin_desc.id, "classic_white")

                win._set_mouse_hand("left")
                self.assertEqual(win._state.layout.mouse_hand, "left")
                self.assertEqual(win._state.layout.mouse_side, "right")
                win._set_mouse_hand("right")
                self.assertEqual(win._state.layout.mouse_side, "left")

                # Drop a new skin pack in while running, then use 刷新皮肤列表.
                self.assertNotIn("cocoa", win._skin_actions)
                make_skin_pack(skins, "cocoa")
                win._act_refresh_skins.trigger()
                self.assertIn("cocoa", win._skin_actions)
                self.assertEqual(win._skin_actions["cocoa"].text(), "自定义 · cocoa")
                win._select_skin_descriptor("cocoa")
                self.assertEqual(win._config.skin, "cocoa")
                self.assertEqual(win._state.skin_desc.id, "cocoa")
                self.assertEqual(load_config(cfg_path).skin, "cocoa")

                # Removing the active pack and refreshing falls back to the default classic_red.
                shutil.rmtree(skins / "cocoa")
                win.refresh_skin_list()
                self.assertNotIn("cocoa", win._skin_actions)
                self.assertEqual(win._config.skin, "classic_red")
                self.assertEqual(win._state.skin_desc.id, "classic_red")

    def test_window_position_clamps_above_taskbar_and_multi_monitor_dead_zones(self) -> None:
        w, h = int(BASE_WIDTH), int(BASE_HEIGHT)
        # Single 1920x1080 screen with 40px taskbar -> availableGeometry (0, 0, 1919, 1039)
        single = [(0, 0, 1919, 1039)]
        # Attempting to drag far below the taskbar clamps so the keyboard sits right above the taskbar!
        cx, cy = clamp_window_position(600, 960, w, h, single, anchor_point=(800, 1035), scale=1.0)
        self.assertEqual(cx, 600)
        self.assertLessEqual(cy + h, 1039 + 1 + 14)
        self.assertGreaterEqual(cy, 0 - 14)

        # Attempting to drag past left/right/top outer borders stays firmly on-screen
        cx_l, cy_t = clamp_window_position(-500, -300, w, h, single, scale=1.0)
        self.assertGreaterEqual(cx_l, -48)
        self.assertGreaterEqual(cy_t, -14)
        cx_r, _ = clamp_window_position(2500, 400, w, h, single, scale=1.0)
        self.assertLessEqual(cx_r + w, 1919 + 1 + 18)

        # Dual monitors of unequal height: shorter left monitor (1920x1040), taller right monitor (1920x1400)
        dual = [(0, 0, 1919, 1039), (1920, 0, 3839, 1399)]
        # Dragging down on the shorter monitor must clamp at 1039 (NOT sink into dead zone below it!)
        _, cy_left = clamp_window_position(400, 1200, w, h, dual, anchor_point=(600, 1030), scale=1.0)
        self.assertLessEqual(cy_left + h, 1039 + 1 + 14)
        # Dragging across the shared vertical seam between monitors remains unrestricted horizontally
        cx_seam, _ = clamp_window_position(1760, 400, w, h, dual, anchor_point=(1900, 500), scale=1.0)
        self.assertEqual(cx_seam, 1760)

    def test_startup_clears_stale_click_through_and_tray_double_click_never_locks(self) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "cfg.json"
            win = ShibaV2Window(
                ShibaV2Config(click_through=True),
                config_path=cfg_path,
                enable_input_listener=False,
            )
            self.addCleanup(win.close)
            # Stale click_through=True from a prior session must reset to draggable on startup
            self.assertFalse(win._config.click_through)
            self.assertFalse(win._act_click_through.isChecked())

            # Double-clicking tray icon must NEVER silently enable click-through!
            win._on_tray_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
            self.assertFalse(win._config.click_through)

            # When explicitly enabled via menu, double-clicking tray icon rescues & disables it!
            win._act_click_through.setChecked(True)
            self.assertTrue(win._config.click_through)
            win._on_tray_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
            self.assertFalse(win._config.click_through)
            self.assertFalse(win._act_click_through.isChecked())

    def test_fifty_percent_scale_option_menu_sizing_and_render(self) -> None:
        cfg = ShibaV2Config(scale=0.5).sanitized()
        self.assertEqual(cfg.scale, 0.5)
        self.assertEqual(ShibaV2Config(scale=0.1).sanitized().scale, 0.5)

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "cfg.json"
            win = ShibaV2Window(ShibaV2Config(scale=1.0), config_path=cfg_path, enable_input_listener=False)
            self.addCleanup(win.close)
            top = {a.text(): a for a in win._menu.actions() if a.text()}
            scale_texts = [a.text() for a in top["缩放大小"].menu().actions() if a.text()]
            self.assertEqual(scale_texts, ["50%", "75%", "100%", "125%", "150%"])

            win._set_scale(0.5)
            self.assertEqual(win._config.scale, 0.5)
            self.assertEqual(win.width(), int(round(BASE_WIDTH * 0.5)))
            self.assertEqual(win.height(), int(round(BASE_HEIGHT * 0.5)))
            self.assertEqual(load_config(cfg_path).scale, 0.5)

            # Verify 50% render has transparent corners and visible character
            img = QImage(win.width(), win.height(), QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            win._renderer.render(p, win._state, scale=0.5, opacity=1.0)
            p.end()
            self.assertEqual(img.pixelColor(2, 2).alpha(), 0)
            body_sum = sum(img.pixelColor(x, y).alpha() for x in range(55, 155, 8) for y in range(35, 140, 8))
            self.assertGreater(body_sum, 0)

    def test_christmas_shiba_skin_loads_with_festive_theme_and_renders_clean(self) -> None:
        ids = refresh_skins()
        self.assertIn("christmas_shiba", ids)
        desc = resolve_skin_descriptor("christmas_shiba")
        self.assertEqual(desc.label, "经典黄柴 · 圣诞限定")
        self.assertEqual(desc.eye_mode, "classic")
        self.assertEqual(desc.arm_mode, "paw")
        self.assertEqual(desc.keyboard_theme, "christmas")
        self.assertEqual(desc.tail_asset, "tail.png")

        rig = get_skin_rig("christmas_shiba")
        self.assertTrue(rig.has_separate_tail)

        renderer = ShibaV2Renderer()
        for hand in ("right", "left"):
            state = ShibaV2State(ShibaV2Config(skin="christmas_shiba", mouse_hand=hand), today_iso="2026-12-25")
            state.process_input_events([KeyInputEvent("SPACE", True), MouseInputEvent(left_down=True)])
            state.step(0.016)
            img = render_image(renderer, state)
            self.assertEqual(img.pixelColor(4, 4).alpha(), 0)
            self.assertEqual(img.pixelColor(int(BASE_WIDTH) - 5, 4).alpha(), 0)
            # Verify festive pine-green mousepad pixel renders visibly
            pad_px = img.pixelColor(int(round(state.layout.mouse_base_cx - 28)), int(round(state.layout.mouse_base_cy)))
            self.assertGreater(pad_px.alpha(), 240)
            self.assertGreater(pad_px.green(), pad_px.red())


if __name__ == "__main__":
    unittest.main()
