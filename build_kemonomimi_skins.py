"""Self-contained kemonomimi (兽娘) skin pack builder for ShibaKey V2.

Populates 4 ready-to-use custom skin packs under ``shiba_pet_v2/skins/``:
  - ``skins/squirrel_maid/`` (兽娘 · 松鼠娘)
  - ``skins/raccoon_hat/``   (兽娘 · 浣熊娘)
  - ``skins/honey_bear/``    (兽娘 · 熊娘)
  - ``skins/shiba_school/``  (兽娘 · 柴犬娘)

Also stores the 4 cleaned 480x520 RGBA base cutouts in ``skins/_sources/`` so
re-running ``build_kemonomimi_skins.py`` inside the repository is 100%
self-contained with zero external dependencies.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent
SKINS_DIR = PROJECT_ROOT / "skins"
SOURCES_DIR = SKINS_DIR / "_sources"
SPRITE_SIZE: tuple[int, int] = (480, 520)


KEMONOMIMI_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": "squirrel_maid",
        "label": "兽娘 · 松鼠娘",
        "raw_filename": "raw_squirrel_girl.png",
        "source_filename": "squirrel_maid_base.png",
        "ink_color": "#3B281E",
        "happy_ink": "#4A2E20",
        "mousepad_color": "#7D5A4A",
        "mousepad_trim_color": "#F7E8D8",
        "cuff_main": "#6B4A3A",
        "cuff_trim": "#FFF9F0",
        "accent_bow": "#9E3B33",
        "frilly": True,
        "left_shoulder_sprite": (195.0, 282.0),
        "right_shoulder_sprite": (323.0, 282.0),
        "arm_style": {
            "upper_color": "#FFF9F1",
            "lower_color": "#FAF0E4",
            "split_t": 1.0,
            "bare_forearm": False,
            "cuff_main": "#6B4A3A",
            "cuff_trim": "#FFF9F0",
            "accent_bow": "#9E3B33",
            "frilly": True,
            "shoulder_radius": 8.6,
            "mid_radius": 10.4,
            "wrist_radius": 8.2,
            "elbow_bend": 13.0,
        },
        # Exact sprite-space (480x520) eye boxes & centers
        "left_eye_box": (207, 144, 243, 177),
        "right_eye_box": (267, 144, 304, 177),
        "left_eye_sprite": (225.5, 161.5),
        "right_eye_sprite": (285.5, 161.5),
        "iris_radius": 13.5,
        "happy_eye_rx": 13.5,
        "happy_eye_ry": 6.6,
        "preserve_bang_warmth": False,
        # Lowered compact desk rig (kb_top_y = 252.0 aligns with waist apron, skirt <= 310)
        "shiba_rect": (90.0, 72.0, 224.0, 240.0),
        "pet_head_y": 148.0,
    },
    {
        "id": "raccoon_hat",
        "label": "兽娘 · 浣熊娘",
        "raw_filename": "raw_raccoon_girl.png",
        "source_filename": "raccoon_hat_base.png",
        "ink_color": "#262328",
        "happy_ink": "#3D2922",
        "mousepad_color": "#4A627A",
        "mousepad_trim_color": "#EDE2CE",
        "cuff_main": "#4F6D82",
        "cuff_trim": "#28384D",
        "accent_bow": "#E2B96F",
        "frilly": True,
        "left_shoulder_sprite": (200.0, 329.0),
        "right_shoulder_sprite": (340.0, 329.0),
        "arm_style": {
            "upper_color": "#648399",
            "lower_color": "#58768C",
            "split_t": 1.0,
            "bare_forearm": False,
            "cuff_main": "#28384D",
            "cuff_trim": "#EDE2CE",
            "accent_bow": "#E2B96F",
            "frilly": True,
            "shoulder_radius": 9.0,
            "mid_radius": 10.6,
            "wrist_radius": 8.4,
            "elbow_bend": 13.5,
        },
        "left_eye_box": (206, 185, 251, 229),
        "right_eye_box": (287, 185, 332, 229),
        "left_eye_sprite": (230.0, 206.5),
        "right_eye_sprite": (308.0, 206.5),
        "iris_radius": 22.0,
        "happy_eye_rx": 16.2,
        "happy_eye_ry": 7.8,
        "preserve_bang_warmth": True,
        "shiba_rect": (90.0, 71.0, 222.0, 241.0),
        "pet_head_y": 154.0,
    },
    {
        "id": "honey_bear",
        "label": "兽娘 · 熊娘",
        "raw_filename": "raw_bear_girl.png",
        "source_filename": "honey_bear_base.png",
        "ink_color": "#3E2A1C",
        "happy_ink": "#4D301E",
        "mousepad_color": "#C98A2C",
        "mousepad_trim_color": "#FFF3D6",
        "cuff_main": "#FFD15C",
        "cuff_trim": "#FFFDF7",
        "accent_bow": "#F39C28",
        "frilly": True,
        "left_shoulder_sprite": (186.0, 304.0),
        "right_shoulder_sprite": (296.0, 304.0),
        "arm_style": {
            "upper_color": "#FFFDF7",
            "lower_color": "#FFD86B",
            "split_t": 0.42,
            "bare_forearm": False,
            "cuff_main": "#FFC845",
            "cuff_trim": "#FFFDF7",
            "accent_bow": "#F39C28",
            "frilly": True,
            "shoulder_radius": 9.4,
            "mid_radius": 11.8,
            "wrist_radius": 8.4,
            "elbow_bend": 15.0,
        },
        "left_eye_box": (180, 182, 225, 224),
        "right_eye_box": (259, 182, 304, 224),
        "left_eye_sprite": (202.0, 204.5),
        "right_eye_sprite": (282.0, 204.5),
        "iris_radius": 19.0,
        "happy_eye_rx": 16.5,
        "happy_eye_ry": 8.0,
        "preserve_bang_warmth": False,
        "shiba_rect": (92.0, 71.0, 222.0, 240.0),
        "pet_head_y": 153.0,
    },
    {
        "id": "shiba_school",
        "label": "兽娘 · 柴犬娘",
        "raw_filename": "raw_shiba_girl.png",
        "source_filename": "shiba_school_base.png",
        "ink_color": "#292220",
        "happy_ink": "#432A1E",
        "mousepad_color": "#3E5576",
        "mousepad_trim_color": "#F6EBDC",
        "cuff_main": "#314868",
        "cuff_trim": "#FFFBF2",
        "accent_bow": "#F4A63A",
        "frilly": False,
        "left_shoulder_sprite": (189.0, 314.0),
        "right_shoulder_sprite": (296.0, 314.0),
        "arm_style": {
            "upper_color": "#FBF7EE",
            "lower_color": "#384E6D",
            "split_t": 0.48,
            "bare_forearm": False,
            "cuff_main": "#314868",
            "cuff_trim": "#FFFBF2",
            "accent_bow": "#F4A63A",
            "frilly": False,
            "shoulder_radius": 9.6,
            "mid_radius": 10.6,
            "wrist_radius": 8.6,
            "elbow_bend": 13.5,
        },
        "left_eye_box": (172, 174, 229, 229),
        "right_eye_box": (265, 174, 322, 229),
        "left_eye_sprite": (203.0, 204.0),
        "right_eye_sprite": (291.5, 204.0),
        "iris_radius": 19.0,
        "happy_eye_rx": 17.6,
        "happy_eye_ry": 8.4,
        "preserve_bang_warmth": True,
        "shiba_rect": (92.0, 66.0, 220.0, 241.0),
        "pet_head_y": 150.0,
    },
)


def _disk(radius: int) -> np.ndarray:
    yy, xx = np.ogrid[-radius : radius + 1, -radius : radius + 1]
    return (xx * xx + yy * yy) <= radius * radius


def _repair_bear_cutout(im: Image.Image) -> Image.Image:
    """Repair enclosed white-bow / white-sleeve alpha holes and remove stray outer hairline specks on honey_bear."""
    arr = np.asarray(im, dtype=np.float32).copy()
    h, w, _ = arr.shape
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]

    # 1. Remove ultra-faint ghost fringe & thin disconnected hairline specks outside ears/twin-tails
    solid = alpha > 48.0
    opened = ndimage.binary_opening(solid, structure=_disk(2))
    lbl, num = ndimage.label(opened)
    if num > 0:
        sizes = ndimage.sum(opened, lbl, range(1, num + 1))
        main_body = lbl == (int(np.argmax(sizes)) + 1)
        keep_zone = ndimage.binary_dilation(main_body, structure=_disk(3))
        alpha = np.where(keep_zone, alpha, 0.0)

    # 2. Close tiny contour gaps on the top white hair-bow & white sailor sleeves so binary_fill_holes restores them
    fg = alpha > 36.0
    yy, xx = np.indices((h, w))
    wrist_bridge = (
        ((yy >= 548) & (yy <= 562) & (xx >= 332) & (xx <= 368))
        | ((yy >= 548) & (yy <= 562) & (xx >= 544) & (xx <= 580))
    )
    # Bridge the faint white-on-white top rim of the left & right hair-bow loops (y ~ 102..110 in 900x920)
    bow_left_y = np.round(np.interp(xx, [355, 385, 415, 445], [100, 105, 108, 128]))
    bow_right_y = np.round(np.interp(xx, [485, 515, 542, 566], [122, 107, 102, 99]))
    bow_rim = (
        ((xx >= 355) & (xx <= 445) & (np.abs(yy - bow_left_y) <= 2.0))
        | ((xx >= 485) & (xx <= 566) & (np.abs(yy - bow_right_y) <= 2.0))
    )
    filled_sil = ndimage.binary_fill_holes(fg | wrist_bridge | bow_rim)

    # Restrict restoration strictly to upper ribbon bow (y < 235) and torso/sleeves/skirt (x in 315..600, y in 390..785)
    valid_restore = ((yy >= 96) & (yy < 240) & (xx >= 340) & (xx <= 575)) | (
        (xx >= 315) & (xx <= 600) & (yy >= 390) & (yy <= 785)
    )
    missing_white = filled_sil & (alpha < 245.0) & valid_restore

    if missing_white.any():
        warm_white = np.array([255.0, 252.0, 246.0], dtype=np.float32)
        rim_col = np.array([124.0, 92.0, 66.0], dtype=np.float32)
        blend_w = np.clip((255.0 - alpha) / 255.0, 0.0, 1.0)
        is_added_rim = bow_rim & (alpha < 80.0)
        for c in range(3):
            fill_c = np.where(is_added_rim, rim_col[c], warm_white[c])
            rgb[:, :, c] = np.where(
                missing_white,
                rgb[:, :, c] * (1.0 - blend_w) + fill_c * blend_w,
                rgb[:, :, c],
            )
        alpha = np.where(missing_white, 255.0, alpha)

    # Decontaminate white matte halo on remaining outer semi-transparent boundary pixels
    edge = (alpha > 0.0) & (alpha < 245.0)
    a_norm = np.clip(alpha / 255.0, 0.12, 1.0)
    white_bg = np.array([255.0, 255.0, 255.0], dtype=np.float32)
    decontam = (rgb - (1.0 - a_norm[:, :, None]) * white_bg[None, None, :]) / a_norm[:, :, None]
    rgb = np.where(edge[:, :, None], np.clip(decontam, 0.0, 255.0), rgb)

    soft_a = ndimage.gaussian_filter(alpha, sigma=0.55)
    alpha = np.where(alpha > 242.0, 255.0, np.where(alpha < 14.0, 0.0, soft_a))
    return Image.fromarray(np.dstack([rgb, alpha]).astype(np.uint8), mode="RGBA")


def extract_clean_character(raw_path: Path, out_size: tuple[int, int] = SPRITE_SIZE) -> Image.Image:
    """Extract clean 480x520 RGBA character cutout with zero background pockets and zero edge halo."""
    im = Image.open(raw_path).convert("RGBA")
    arr = np.asarray(im, dtype=np.float32)
    h, w, _ = arr.shape

    if arr[:, :, 3].min() < 10.0 and (arr[:4, :4, 3].mean() < 5.0):
        cutout = _repair_bear_cutout(im)
        alpha = np.asarray(cutout, dtype=np.float32)[:, :, 3]
    else:
        rgb = arr[:, :, :3]
        rim = np.concatenate(
            [
                rgb[:4, :, :].reshape(-1, 3),
                rgb[-4:, :, :].reshape(-1, 3),
                rgb[:, :4, :].reshape(-1, 3),
                rgb[:, -4:, :].reshape(-1, 3),
            ],
            axis=0,
        )
        bg_color = np.median(rim, axis=0)
        dist = np.linalg.norm(rgb - bg_color[None, None, :], axis=2)

        bg_candidates = dist < 44.0
        border_seed = np.zeros((h, w), dtype=bool)
        border_seed[0, :] = True
        border_seed[-1, :] = True
        border_seed[:, 0] = True
        border_seed[:, -1] = True

        labeled, _ = ndimage.label(bg_candidates)
        border_labels = np.unique(labeled[border_seed & bg_candidates])
        exterior_bg = np.isin(labeled, border_labels) & (labeled > 0)

        # Catch true enclosed flat-color background pockets between hair/neck/arms/tail
        # (never inside the face oval or lower skirt ruffles!)
        yy, xx = np.indices((h, w))
        in_face_core = (xx > int(w * 0.39)) & (xx < int(w * 0.61)) & (yy > int(h * 0.28)) & (yy < int(h * 0.44))
        local_mean = ndimage.uniform_filter(rgb, size=(3, 3, 1))
        local_var = ndimage.uniform_filter((rgb - local_mean) ** 2, size=(3, 3, 1)).mean(axis=2)
        pocket_core = (dist < 16.5) & (local_var < 16.0) & (yy < int(h * 0.83)) & (~in_face_core)
        pocket_grow = (dist < 28.0) & (yy < int(h * 0.84)) & (~in_face_core)
        plbl, n_pockets = ndimage.label(pocket_grow)
        if n_pockets > 0:
            core_labels = np.unique(plbl[pocket_core & (plbl > 0)])
            for lbl_id in core_labels:
                region = plbl == lbl_id
                if int(region.sum()) >= 16:
                    exterior_bg |= region

        dilated_bg = ndimage.binary_dilation(exterior_bg, iterations=2)
        boundary_band = dilated_bg & (~exterior_bg)

        alpha = np.where(exterior_bg, 0.0, 255.0)
        band_ramp = np.clip((dist - 14.0) / 35.0, 0.0, 1.0) * 255.0
        alpha = np.where(boundary_band, np.minimum(alpha, band_ramp), alpha)

        fg_mask = alpha > 24.0
        fg_lbl, num_fg = ndimage.label(fg_mask)
        if num_fg > 1:
            sizes = ndimage.sum(fg_mask, fg_lbl, range(1, num_fg + 1))
            largest_lbl = int(np.argmax(sizes)) + 1
            keep = np.zeros_like(fg_mask)
            for lbl_idx, sz in enumerate(sizes, start=1):
                if lbl_idx == largest_lbl or sz > 450:
                    keep |= fg_lbl == lbl_idx
            alpha = np.where(keep, alpha, 0.0)

        soft_alpha = ndimage.gaussian_filter(alpha, sigma=0.62)
        alpha = np.where(alpha > 245.0, 255.0, np.where(alpha < 8.0, 0.0, soft_alpha))

        edge = (alpha > 0.0) & (alpha < 250.0)
        a_norm = np.clip(alpha / 255.0, 0.08, 1.0)
        decontam = (rgb - (1.0 - a_norm[:, :, None]) * bg_color[None, None, :]) / a_norm[:, :, None]
        rgb_clean = np.where(edge[:, :, None], np.clip(decontam, 0.0, 255.0), rgb)

        cutout = Image.fromarray(np.dstack([rgb_clean, alpha]).astype(np.uint8), mode="RGBA")

    ys, xs = np.where(alpha > 12.0)
    if len(xs) == 0:
        return cutout.resize(out_size, Image.Resampling.LANCZOS)

    x0, x1 = max(0, int(xs.min()) - 4), min(w, int(xs.max()) + 5)
    y0, y1 = max(0, int(ys.min()) - 4), min(h, int(ys.max()) + 5)
    cropped = cutout.crop((x0, y0, x1, y1))

    tw, th = out_size
    cw, ch = cropped.size
    scale = min((tw - 16) / cw, (th - 14) / ch)
    nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    paste_x = (tw - nw) // 2
    paste_y = th - nh - 6  # Leaves clean 6px bottom buffer so nothing ever pokes below keyboard!
    canvas.paste(resized, (paste_x, paste_y), resized)

    # Gently feather bottom 2px of sprite silhouette as extra safeguard
    c_arr = np.asarray(canvas, dtype=np.float32).copy()
    ys_c, _ = np.where(c_arr[:, :, 3] > 8.0)
    if len(ys_c) > 0:
        ymax = int(ys_c.max())
        c_arr[ymax, :, 3] *= 0.45
        if ymax - 1 >= 0:
            c_arr[ymax - 1, :, 3] *= 0.82
    return Image.fromarray(np.clip(c_arr, 0, 255).astype(np.uint8), mode="RGBA")


def inpaint_anime_eyes(base_im: Image.Image, spec: dict[str, Any]) -> Image.Image:
    """Inpaint both anime eyes + eyelashes into seamless warm face skin while keeping bangs, brows, and blush."""
    arr = np.asarray(base_im, dtype=np.float32).copy()
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    h, w, _ = arr.shape
    yy, xx = np.indices((h, w))

    for box_key, center_key in (
        ("left_eye_box", "left_eye_sprite"),
        ("right_eye_box", "right_eye_sprite"),
    ):
        x0, y0, x1, y1 = spec[box_key]
        icx, icy = spec[center_key]
        iris_r = float(spec.get("iris_radius", 16.5))

        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        lum = 0.299 * r + 0.587 * g + 0.114 * b

        # Rounded-rectangle box (p=4 super-ellipse) so 45-degree winged outer eyelashes are 100% included!
        bcx, bcy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        brx, bry = 0.5 * (x1 - x0) + 1.5, 0.5 * (y1 - y0) + 1.5
        super_d = (np.abs(xx - bcx) / brx) ** 4 + (np.abs(yy - bcy) / bry) ** 4
        in_box = (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1) & (super_d <= 1.22)

        # Tight detector of ONLY true eye pixels (sparing warm bang shadows & rosy cheek skin around the eye!):
        # 1. Dark eyelashes, eye outline, pupil & dark iris
        dark_eye = lum < 204.0
        # 2. Cool/neutral white sclera & specular highlights
        white_sclera = (lum > 234.0) & ((r - b) < 22.0) & ((r - g) < 12.0)
        # 3. Entire eyeball iris/sclera oval around eye center (100% eyeball, never cheek skin)
        in_iris = (((xx - icx) / iris_r) ** 2 + ((yy - icy) / (iris_r * 0.88)) ** 2) <= 1.0

        raw_eye = in_box & (dark_eye | white_sclera | in_iris)

        # Preserve warm golden hair bang locks dipping into the upper rim on raccoon_hat & shiba_school
        if spec.get("preserve_bang_warmth", False):
            upper_zone = yy < (icy - 3.5)
            warm_bang = upper_zone & (lum > 134.0) & ((r - b) > 54.0) & ((g - b) > 27.0)
            raw_eye = raw_eye & (~warm_bang)

        # Dilate by 2px so anti-aliased eyelash & sclera fringes are 100% captured
        core_mask = ndimage.binary_dilation(raw_eye, structure=_disk(2)) & in_box
        if spec.get("preserve_bang_warmth", False):
            upper_zone = yy < (icy - 4.0)
            warm_bang_core = upper_zone & (lum > 140.0) & ((r - b) > 56.0) & ((g - b) > 29.0)
            core_mask = core_mask & (~warm_bang_core)

        # Fill any tiny pinholes inside the eye mask itself
        core_mask = ndimage.binary_fill_holes(core_mask) & in_box

        # Local ROI harmonic Laplace solve:
        # Genuine face AND rosy-cheek skin pixels outside core_mask act as exact pixel-by-pixel Dirichlet boundary;
        # dark hair/sidelock ink & golden hair act as zero-flux Neumann boundary so zero hair pigment bleeds in!
        pad = 12
        rx0, ry0 = max(0, x0 - pad), max(0, y0 - pad)
        rx1, ry1 = min(w, x1 + pad + 1), min(h, y1 + pad + 1)

        roi_rgb = rgb[ry0:ry1, rx0:rx1].copy()
        roi_alpha = alpha[ry0:ry1, rx0:rx1]
        roi_core = core_mask[ry0:ry1, rx0:rx1]
        roi_r, roi_g, roi_b = roi_rgb[:, :, 0], roi_rgb[:, :, 1], roi_rgb[:, :, 2]
        roi_lum = 0.299 * roi_r + 0.587 * roi_g + 0.114 * roi_b

        is_orange_hair = ((roi_r - roi_b) > 54.0) & ((roi_g - roi_b) > 28.0) & (roi_g < 212.0)
        roi_valid_skin = (
            (~roi_core)
            & (~is_orange_hair)
            & (roi_alpha > 240.0)
            & (roi_lum > 196.0)
            & (roi_r > 228.0)
            & (roi_g > 186.0)
            & (roi_b > 172.0)
        )

        fallback_col = (
            np.median(roi_rgb[roi_valid_skin], axis=0)
            if roi_valid_skin.any()
            else np.array([253.0, 238.0, 225.0], dtype=np.float32)
        )

        solve_free = ~roi_valid_skin
        u = roi_rgb.copy()
        for row_i in range(u.shape[0]):
            row_skin = roi_valid_skin[row_i]
            row_col = np.median(roi_rgb[row_i, row_skin], axis=0) if row_skin.any() else fallback_col
            u[row_i, solve_free[row_i]] = row_col

        for _ in range(260):
            up = np.pad(u, ((1, 1), (1, 1), (0, 0)), mode="edge")
            avg = (
                0.20 * up[:-2, 1:-1]
                + 0.20 * up[2:, 1:-1]
                + 0.20 * up[1:-1, :-2]
                + 0.20 * up[1:-1, 2:]
                + 0.05 * up[:-2, :-2]
                + 0.05 * up[:-2, 2:]
                + 0.05 * up[2:, :-2]
                + 0.05 * up[2:, 2:]
            )
            u[solve_free] = avg[solve_free]

        # Seamless feather: 1.0 over 100% of core_mask, smoothly tapering over 2.5px into valid surrounding skin ONLY
        feather_halo = ndimage.gaussian_filter(roi_core.astype(np.float32), sigma=1.6)
        blend_2d = np.where(
            roi_core,
            1.0,
            np.where(roi_valid_skin, np.clip(feather_halo * 1.35, 0.0, 0.85), 0.0),
        )
        blend = blend_2d[:, :, None]
        rgb[ry0:ry1, rx0:rx1] = roi_rgb * (1.0 - blend) + u * blend

    out = np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8)
    return Image.fromarray(out, mode="RGBA")


def render_happy_body(eyeless_im: Image.Image, spec: dict[str, Any]) -> Image.Image:
    """Draw cute hand-drawn warm-brown curved '^ ^' smiling anime eyes + soft rosy blush onto body_eyeless."""
    arr = np.asarray(eyeless_im.convert("RGBA"), dtype=np.uint8)
    h, w, _ = arr.shape
    # Convert RGBA -> BGRA for QImage
    bgra = arr[:, :, [2, 1, 0, 3]].copy()
    qimg = QImage(bgra.data, w, h, w * 4, QImage.Format.Format_ARGB32)
    canvas = qimg.copy()

    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    ink = QColor(spec["happy_ink"])
    rx = float(spec["happy_eye_rx"])
    ry = float(spec["happy_eye_ry"])

    eyes = (
        (*spec["left_eye_sprite"], -1.0),
        (*spec["right_eye_sprite"], 1.0),
    )

    for cx, cy, side_sign in eyes:
        # 1. Soft warm rosy cheek glow just beneath the smiling eye
        blush_cx = cx + side_sign * 3.5
        blush_cy = cy + ry + 11.5
        grad = QRadialGradient(QPointF(blush_cx, blush_cy), rx * 1.15)
        grad.setColorAt(0.0, QColor(255, 134, 128, 72))
        grad.setColorAt(0.65, QColor(255, 152, 144, 28))
        grad.setColorAt(1.0, QColor(255, 160, 150, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(blush_cx, blush_cy), rx * 1.15, ry * 0.95)

        # 2. Tapered Nendoroid-style happy '^' crescent arch with subtle cute outer lash flick
        outer_x = cx + side_sign * rx
        inner_x = cx - side_sign * (rx * 0.94)
        base_y = cy + ry * 0.42
        peak_y_top = cy - ry * 0.88
        peak_y_bot = cy - ry * 0.18

        arch = QPainterPath()
        arch.moveTo(inner_x, base_y + 0.8)
        arch.cubicTo(
            cx - side_sign * (rx * 0.45),
            peak_y_top,
            cx + side_sign * (rx * 0.48),
            peak_y_top,
            outer_x,
            base_y + 1.4,
        )
        arch.cubicTo(
            cx + side_sign * (rx * 0.44),
            peak_y_bot,
            cx - side_sign * (rx * 0.42),
            peak_y_bot,
            inner_x,
            base_y + 0.8,
        )
        arch.closeSubpath()

        p.setPen(QPen(ink, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(ink)
        p.drawPath(arch)

        # Tiny cute outer eyelash flick
        flick = QPainterPath()
        flick.moveTo(outer_x - side_sign * 2.2, base_y - 1.2)
        flick.quadTo(outer_x + side_sign * 2.4, base_y - 2.0, outer_x + side_sign * 4.2, base_y - 4.0)
        p.setPen(QPen(ink, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(flick)

    p.end()

    ptr = canvas.constBits()
    out_bgra = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()
    out_rgba = out_bgra[:, :, [2, 1, 0, 3]]
    return Image.fromarray(out_rgba, mode="RGBA")


def render_cuffed_hand_sprite(
    out_path: Path,
    *,
    cuff_main: str,
    cuff_trim: str,
    accent_bow: str,
    ink_color: str,
    raised: bool,
    frilly: bool = True,
) -> None:
    """Draw a crisp 140x150 outfit-matched chibi cuffed hand (paw_down / paw_up)."""
    w, h = 140, 150
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    ink = QColor(ink_color)
    skin_top = QColor("#FFF3E6")
    skin_bot = QColor("#FDDCC4")
    blush = QColor(255, 168, 152, 135)

    p.save()
    if raised:
        p.translate(70.0, 92.0)
        p.rotate(-6.0)
        p.translate(-70.0, -98.0)

    # 1. Sleeve upper puff / wrist cuff
    sleeve_path = QPainterPath()
    sleeve_path.moveTo(42.0, 34.0)
    sleeve_path.cubicTo(48.0, 24.0, 92.0, 24.0, 98.0, 34.0)
    sleeve_path.cubicTo(108.0, 50.0, 106.0, 68.0, 96.0, 76.0)
    sleeve_path.lineTo(44.0, 76.0)
    sleeve_path.cubicTo(34.0, 68.0, 32.0, 50.0, 42.0, 34.0)
    sleeve_path.closeSubpath()

    p.setPen(QPen(ink, 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor(cuff_main))
    p.drawPath(sleeve_path)

    # 2. Frill ruffle or navy-gold varsity band
    if frilly:
        frill = QPainterPath()
        frill.moveTo(36.0, 72.0)
        for idx in range(5):
            x_start = 36.0 + idx * 13.6
            x_mid = x_start + 6.8
            x_end = x_start + 13.6
            frill.quadTo(x_mid, 86.0, x_end, 72.0)
        frill.lineTo(102.0, 63.0)
        frill.quadTo(70.0, 68.0, 38.0, 63.0)
        frill.closeSubpath()
        p.setPen(QPen(ink, 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(cuff_trim))
        p.drawPath(frill)
    else:
        band_rect = QRectF(39.0, 62.0, 62.0, 16.0)
        p.setPen(QPen(ink, 3.8))
        p.setBrush(QColor(cuff_trim))
        p.drawRoundedRect(band_rect, 7.0, 7.0)
        p.setPen(QPen(QColor(accent_bow), 3.0))
        p.drawLine(QPointF(43.0, 70.0), QPointF(97.0, 70.0))

    # 3. Cute chubby Nendoroid-style anime hand (palm center around (70, 102))
    hand = QPainterPath()
    if not raised:
        hand.moveTo(45.0, 77.0)
        hand.cubicTo(34.0, 90.0, 36.0, 118.0, 54.0, 124.0)
        hand.cubicTo(65.0, 128.0, 82.0, 127.0, 92.0, 121.0)
        hand.cubicTo(106.0, 113.0, 105.0, 88.0, 94.0, 77.0)
        hand.closeSubpath()
    else:
        hand.moveTo(46.0, 75.0)
        hand.cubicTo(35.0, 86.0, 37.0, 112.0, 55.0, 119.0)
        hand.cubicTo(67.0, 123.0, 84.0, 121.0, 94.0, 114.0)
        hand.cubicTo(106.0, 104.0, 104.0, 84.0, 93.0, 75.0)
        hand.closeSubpath()

    grad = QLinearGradient(70.0, 76.0, 70.0, 126.0)
    grad.setColorAt(0.0, skin_top)
    grad.setColorAt(1.0, skin_bot)
    p.setPen(QPen(ink, 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QBrush(grad))
    p.drawPath(hand)

    # Soft peach blush at fingertips
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(blush)
    p.drawEllipse(QPointF(70.0, 113.0 if not raised else 108.0), 18.0, 7.5)

    # Subtle cute anime finger dimples
    p.setPen(QPen(QColor(ink.red(), ink.green(), ink.blue(), 175), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    y_f = 114.0 if not raised else 108.0
    p.drawLine(QPointF(61.0, y_f), QPointF(62.0, y_f + 7.5))
    p.drawLine(QPointF(77.0, y_f), QPointF(76.0, y_f + 7.5))

    # Signature ribbon bow on frilly cuffs
    if frilly:
        p.setPen(QPen(ink, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(accent_bow))
        left_wing = QPainterPath()
        left_wing.moveTo(70.0, 68.0)
        left_wing.cubicTo(57.0, 59.0, 55.0, 75.0, 70.0, 71.0)
        right_wing = QPainterPath()
        right_wing.moveTo(70.0, 68.0)
        right_wing.cubicTo(83.0, 59.0, 85.0, 75.0, 70.0, 71.0)
        p.drawPath(left_wing)
        p.drawPath(right_wing)
        p.drawEllipse(QPointF(70.0, 69.5), 3.6, 3.6)

    p.restore()
    p.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path))


def _sprite_to_canvas(
    pt_sprite: tuple[float, float],
    shiba_rect: tuple[float, float, float, float],
) -> list[float]:
    sx, sy, sw, sh = shiba_rect
    tw, th = SPRITE_SIZE
    cx = sx + (pt_sprite[0] / tw) * sw
    cy = sy + (pt_sprite[1] / th) * sh
    return [round(cx, 2), round(cy, 2)]


def _hex_rgba(hex_str: str, alpha: int = 255) -> tuple[int, int, int, int]:
    s = hex_str.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), alpha)


def strip_static_arms_and_build_overlay(
    base_im: Image.Image,
    spec: dict[str, Any],
) -> tuple[Image.Image, Image.Image]:
    """Remove frozen tucked-behind-back lower arms and extract collar/puff-sleeve foreground overlay."""
    arr = np.asarray(base_im.convert("RGBA"), dtype=np.float32).copy()
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    h, w, _ = arr.shape
    yy, xx = np.indices((h, w))
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    sid = spec["id"]
    ink_rgba = _hex_rgba(spec["ink_color"])
    erase_mask = np.zeros((h, w), dtype=bool)
    overlay_mask = np.zeros((h, w), dtype=bool)
    seam_strokes: list[list[tuple[float, float]]] = []

    if sid == "squirrel_maid":
        # Erase ONLY the two tiny pale peach forearms tucked below the chocolate puff sleeves (y=293..330)
        in_left_box = (xx >= 173) & (xx <= 212) & (yy >= 293) & (yy <= 332)
        in_right_box = (xx >= 306) & (xx <= 345) & (yy >= 293) & (yy <= 332)
        # Keep the dark-brown skirt flare below the diagonal from (206, 312) to (174, 334) and symmetric right
        above_skirt_l = yy < (312.0 + (206.0 - xx) * 0.78)
        above_skirt_r = yy < (312.0 + (xx - 312.0) * 0.78)
        peach_skin = (r > 205.0) & (g > 165.0) & (b > 135.0) & (alpha > 20.0)
        arm_core = (in_left_box & above_skirt_l & peach_skin) | (in_right_box & above_skirt_r & peach_skin)
        # Dilate by 4px to remove the dark ink border around the bare arm stub while protecting puff sleeves & apron!
        arm_dil = ndimage.binary_dilation(arm_core, structure=_disk(4))
        protect = (
            (yy < 294)
            | ((xx >= 211) & (xx <= 307))
            | (in_left_box & (~above_skirt_l))
            | (in_right_box & (~above_skirt_r))
        )
        erase_mask = arm_dil & (~protect) & (in_left_box | in_right_box)

        # Foreground overlay: both chocolate puff sleeves + ruffled shoulder lace (y <= 295)
        overlay_mask = (
            ((xx >= 156) & (xx <= 216) & (yy >= 224) & (yy <= 296))
            | ((xx >= 302) & (xx <= 362) & (yy >= 224) & (yy <= 296))
        ) & (alpha > 10.0)

    elif sid == "raccoon_hat":
        # Erase the two frozen slate-blue lower forearms below the blue ruffled shoulder caps (y=340..396)
        x_vest_l = 213.0 - (yy - 338.0) * (41.0 / 60.0)
        x_vest_r = 327.0 + (yy - 338.0) * (41.0 / 60.0)
        # Protect orange-white tail on viewer's left (tail is warm orange/cream R - B > 32)
        is_tail = (r - b) > 30.0
        left_arm_zone = (yy >= 341) & (yy <= 394) & (xx >= 156) & (xx < x_vest_l - 1.5) & (~is_tail)
        right_arm_zone = (yy >= 341) & (yy <= 395) & (xx > x_vest_r + 1.5) & (xx <= 386)
        erase_mask = (left_arm_zone | right_arm_zone) & (alpha > 0.0)

        # Foreground overlay: cream+navy Victorian shoulder caps, blue shoulder ruffles, and braided pigtails!
        overlay_mask = (
            ((xx >= 142) & (xx <= 226) & (yy >= 238) & (yy <= 345))
            | ((xx >= 314) & (xx <= 398) & (yy >= 238) & (yy <= 345))
        ) & (~erase_mask) & (alpha > 10.0)

    elif sid == "honey_bear":
        # Erase both static curved white-and-yellow hanging sleeves outside the vertical sailor blouse seams
        # Left blouse edge x=184, Right blouse edge x=298 (y=298..406), strictly above pleated skirt & preserving curls!
        x_skirt_l = 183.0 - np.maximum(0.0, yy - 390.0) * 0.72
        x_skirt_r = 299.0 + np.maximum(0.0, yy - 390.0) * 0.72
        # Preserve warm caramel twin hair curls on outer left/right (curls are x < 164 or x > 318 with warm brown hue)
        is_caramel_curl = ((xx < 166) | (xx > 316)) & (yy < 360) & ((r - g) > 22.0) & ((r - b) > 45.0)
        # Preserve lower curl tails outside x < 140 / x > 342
        is_outer_curl_tail = (xx < 141) | (xx > 341)
        left_sleeve_zone = (yy >= 300) & (yy <= 406) & (xx >= 138) & (xx < x_skirt_l - 1.0) & (~is_caramel_curl) & (~is_outer_curl_tail)
        right_sleeve_zone = (yy >= 300) & (yy <= 406) & (xx > x_skirt_r + 1.0) & (xx <= 344) & (~is_caramel_curl) & (~is_outer_curl_tail)
        erase_mask = (left_sleeve_zone | right_sleeve_zone) & (alpha > 0.0)
        seam_strokes = [
            [(184.0, 302.0), (183.0, 390.0)],
            [(298.0, 302.0), (299.0, 390.0)],
        ]

        # Foreground overlay: white sailor collar & upper shoulder curls only (y <= 342) so lower forearm sweeps in front of hair tips!
        collar_ov = (xx >= 166) & (xx <= 316) & (yy >= 260) & (yy <= 316)
        curls_ov = (((xx >= 80) & (xx <= 185)) | ((xx >= 297) & (xx <= 400))) & (yy >= 240) & (yy <= 342)
        overlay_mask = (collar_ov | curls_ov) & (~erase_mask) & (alpha > 10.0)

    elif sid == "shiba_school":
        # Erase frozen white+navy hanging varsity sleeves outside the jacket body diagonals while keeping golden hair, tail & Shiba pouch!
        x_body_l = 195.0 - (yy - 308.0) * (29.0 / 118.0)
        x_body_r = 294.0 + (yy - 308.0) * (24.0 / 98.0)

        # Distinguish cool white/navy jacket sleeve pixels from warm golden-orange hair, curled tail & yellow Shiba pouch
        is_warm_hair_or_pouch = ((r - b) > 34.0) & (lum > 110.0)
        is_pouch_circle = ((xx - 326.0) ** 2 + (yy - 429.0) ** 2) <= (32.0 ** 2)
        is_tail_zone = (yy >= 406) & (xx <= 156)

        sleeve_box_l = (yy >= 304) & (yy <= 442) & (xx >= 134) & (xx < x_body_l - 1.5) & (~is_tail_zone)
        sleeve_box_r = (yy >= 304) & (yy <= 416) & (xx > x_body_r + 1.5) & (xx <= 358) & (~is_pouch_circle)

        # Cool white upper sleeve OR cool navy lower sleeve
        is_cool_white = (lum > 205.0) & ((r - b) < 28.0) & (alpha > 20.0)
        is_cool_navy = (b >= r - 6.0) & (lum < 145.0) & (alpha > 20.0)
        sleeve_core = (sleeve_box_l | sleeve_box_r) & (is_cool_white | is_cool_navy) & (~is_warm_hair_or_pouch)

        # Dilate by 4px to remove the dark sleeve contour around the frozen arms without eating golden hair/tail/pouch!
        sleeve_dil = ndimage.binary_dilation(sleeve_core, structure=_disk(4))
        protect = (
            is_warm_hair_or_pouch
            | is_pouch_circle
            | ((xx >= x_body_l - 1.0) & (xx <= x_body_r + 1.0))
            | (yy < 304)
        )
        erase_mask = sleeve_dil & (~protect) & (sleeve_box_l | sleeve_box_r)
        # Also remove any stray tiny dark outline specks left disconnected inside the sleeve box
        rem_fg = (alpha > 25.0) & (~erase_mask)
        rlbl, rnum = ndimage.label(rem_fg)
        if rnum > 1:
            rsizes = ndimage.sum(rem_fg, rlbl, range(1, rnum + 1))
            for idx_r, sz_r in enumerate(rsizes, start=1):
                if sz_r < 260:
                    erase_mask |= rlbl == idx_r

        seam_strokes = [
            [(194.5, 310.0), (167.5, 424.0)],
            [(294.5, 310.0), (317.5, 404.0)],
        ]

        # Foreground overlay: navy sailor collar + front hair cheek tips above y <= 310 (follows natural collar diagonal, zero rectangular notch)
        collar_y_max = 304.0 + np.clip(1.0 - np.abs(xx - 244.0) / 72.0, 0.0, 1.0) * 18.0
        collar_ov = (xx >= 176) & (xx <= 314) & (yy >= 262) & (yy <= collar_y_max)
        hair_ov = (((xx >= 100) & (xx <= 198)) | ((xx >= 286) & (xx <= 390))) & (yy >= 218) & (yy <= 298)
        overlay_mask = (collar_ov | hair_ov) & (~erase_mask) & (alpha > 10.0)

    # Smooth 0.7px anti-aliased alpha along newly erased boundaries
    erased_soft = ndimage.gaussian_filter(erase_mask.astype(np.float32), sigma=0.7)
    new_alpha = np.where(erase_mask, 0.0, alpha * np.clip(1.0 - erased_soft * 0.85, 0.0, 1.0))
    new_alpha = np.where(new_alpha < 8.0, 0.0, new_alpha)
    body_arr = arr.copy()
    body_arr[:, :, 3] = np.clip(new_alpha, 0.0, 255.0)
    body_pil = Image.fromarray(body_arr.astype(np.uint8), mode="RGBA")

    if seam_strokes:
        draw = ImageDraw.Draw(body_pil)
        for pts in seam_strokes:
            draw.line(pts, fill=ink_rgba, width=4)

    # Build clean shoulder/collar foreground overlay (soft 1px feather at bottom cut line)
    ov_arr = np.zeros_like(arr, dtype=np.float32)
    ov_soft = ndimage.gaussian_filter(overlay_mask.astype(np.float32), sigma=0.55)
    ov_alpha = np.where(overlay_mask, alpha, alpha * np.clip(ov_soft, 0.0, 1.0))
    ov_alpha = np.where(ov_alpha < 10.0, 0.0, ov_alpha)
    ov_arr[:, :, :3] = rgb
    ov_arr[:, :, 3] = ov_alpha
    overlay_pil = Image.fromarray(np.clip(ov_arr, 0, 255).astype(np.uint8), mode="RGBA")

    return body_pil, overlay_pil


def build_kemonomimi_skins(
    skins_dir: Path = SKINS_DIR,
    raw_dir: Path | None = None,
) -> list[Path]:
    """Generate all 4 kemonomimi skin packs and stage cleaned base cutouts in ``skins/_sources/``."""
    _ = QApplication.instance() or QApplication([])
    sources_dir = skins_dir / "_sources"
    sources_dir.mkdir(parents=True, exist_ok=True)

    built_dirs: list[Path] = []

    for spec in KEMONOMIMI_SPECS:
        src_cutout_path = sources_dir / spec["source_filename"]
        raw_candidate = (raw_dir / spec["raw_filename"]) if raw_dir is not None else None

        if raw_candidate is not None and raw_candidate.is_file():
            body_normal = extract_clean_character(raw_candidate, out_size=SPRITE_SIZE)
            body_normal.save(src_cutout_path)
        elif src_cutout_path.is_file():
            body_normal = Image.open(src_cutout_path).convert("RGBA")
            if body_normal.size != SPRITE_SIZE:
                body_normal = body_normal.resize(SPRITE_SIZE, Image.Resampling.LANCZOS)
        else:
            raise FileNotFoundError(
                f"Missing staged cutout {src_cutout_path} (and no raw image found at {raw_candidate})."
            )

        pack_dir = skins_dir / spec["id"]
        pack_dir.mkdir(parents=True, exist_ok=True)

        body_armless, shoulder_overlay = strip_static_arms_and_build_overlay(body_normal, spec)
        body_eyeless = inpaint_anime_eyes(body_armless, spec)
        body_happy = render_happy_body(body_eyeless, spec)

        body_armless.save(pack_dir / "body_normal.png")
        body_eyeless.save(pack_dir / "body_eyeless.png")
        body_happy.save(pack_dir / "body_happy.png")
        shoulder_overlay.save(pack_dir / "shoulder_overlay.png")

        render_cuffed_hand_sprite(
            pack_dir / "paw_down.png",
            cuff_main=spec["cuff_main"],
            cuff_trim=spec["cuff_trim"],
            accent_bow=spec["accent_bow"],
            ink_color=spec["ink_color"],
            raised=False,
            frilly=spec["frilly"],
        )
        render_cuffed_hand_sprite(
            pack_dir / "paw_up.png",
            cuff_main=spec["cuff_main"],
            cuff_trim=spec["cuff_trim"],
            accent_bow=spec["accent_bow"],
            ink_color=spec["ink_color"],
            raised=True,
            frilly=spec["frilly"],
        )

        sx, sy, sw, sh = spec["shiba_rect"]
        left_eye = _sprite_to_canvas(spec["left_eye_sprite"], spec["shiba_rect"])
        right_eye = _sprite_to_canvas(spec["right_eye_sprite"], spec["shiba_rect"])
        left_shoulder = _sprite_to_canvas(spec["left_shoulder_sprite"], spec["shiba_rect"])
        right_shoulder = _sprite_to_canvas(spec["right_shoulder_sprite"], spec["shiba_rect"])
        face_cx = round(0.5 * (left_eye[0] + right_eye[0]), 2)

        skin_json = {
            "id": spec["id"],
            "label": spec["label"],
            "coat": "red",
            "eye_mode": "anime",
            "arm_mode": "sleeve_arm",
            "arm_style": spec["arm_style"],
            "ink_color": spec["ink_color"],
            "mousepad_color": spec["mousepad_color"],
            "mousepad_trim_color": spec["mousepad_trim_color"],
            "tray_crop_box": [0.16, 0.02, 0.68, 0.56],
            "assets": {
                "body_normal": "body_normal.png",
                "body_happy": "body_happy.png",
                "body_eyeless": "body_eyeless.png",
                "shoulder_overlay": "shoulder_overlay.png",
                "paw_down": "paw_down.png",
                "paw_up": "paw_up.png",
            },
            "rig": {
                "shiba_x": sx,
                "shiba_y": sy,
                "shiba_w": sw,
                "shiba_h": sh,
                "left_eye": left_eye,
                "right_eye": right_eye,
                "left_shoulder": left_shoulder,
                "right_shoulder": right_shoulder,
                "head_tilt_deg": 0.0,
                "eye_scale": 0.85,
                "pet_head": [face_cx, float(spec["pet_head_y"])],
                "pet_rx": 64.0,
                "pet_ry": 54.0,
                "pivot": [face_cx, 285.0],
                "left_wrist": [160.0, 232.0],
                "right_wrist": [246.0, 232.0],
                "paw_scale": 0.96,
            },
        }
        (pack_dir / "skin.json").write_text(
            json.dumps(skin_json, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        built_dirs.append(pack_dir)

    return built_dirs


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ShibaKey V2 kemonomimi skin packs.")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=None,
        help="Optional directory containing raw_*_girl.png to refresh skins/_sources/.",
    )
    parser.add_argument(
        "--skins-dir",
        type=Path,
        default=SKINS_DIR,
        help="Destination skins directory (default: shiba_pet_v2/skins).",
    )
    args = parser.parse_args()
    built = build_kemonomimi_skins(skins_dir=args.skins_dir, raw_dir=args.raw_dir)
    for d in built:
        print("Built skin pack:", d)


if __name__ == "__main__":
    main()
