"""Self-contained Christmas Yellow Shiba skin pack builder for ShibaKey V2.

Populates ``shiba_pet_v2/skins/christmas_shiba/`` ("经典黄柴 · 圣诞限定") with:
  - ``body_happy.png``   (Santa hat + fur-trimmed red bandana + golden bell + clean sitting belly)
  - ``body_eyeless.png`` (harmonic-inpainted eyeless face for live pupil tracking, blink & '> <' rush)
  - ``tail.png``         (separated curled fluffy tail for smooth wagging animation)
  - ``paw_down.png``     (short chubby apricot Shiba paw with festive Santa wrist cuff)
  - ``paw_up.png``       (lifted paw showing pink toe beans + festive Santa wrist cuff)
  - ``skin.json``        (calibrated rig + Christmas pine mousepad & Christmas keyboard theme)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import shutil

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

PROJECT_ROOT = Path(__file__).resolve().parent
SKINS_DIR = PROJECT_ROOT / "skins"
SOURCES_DIR = SKINS_DIR / "_sources"
PACK_DIR = SKINS_DIR / "christmas_shiba"
ARCHIVED_SOURCE = SOURCES_DIR / "christmas_shiba_source.jpg"

PAD = 16
ASSET_SCALE = 0.44  # 928x1232 -> 408x542 high-DPI retina sprite

# Canvas placement in 410x330 logical space (aligns eye & head position seamlessly with classic_red)
SHIBA_X = 84.0
SHIBA_Y = 4.0
SHIBA_W = 210.0
SHIBA_H = 278.0


def _disk(radius: int) -> np.ndarray:
    yy, xx = np.ogrid[-radius : radius + 1, -radius : radius + 1]
    return (xx * xx + yy * yy) <= radius * radius


def _inpaint_mask(rgb: np.ndarray, mask: np.ndarray, iterations: int = 100) -> np.ndarray:
    """Smooth harmonic inpainting of small ink regions using surrounding fur colors."""
    out = rgb.astype(np.float32).copy()
    dilated = ndimage.binary_dilation(mask, structure=_disk(3))
    border = dilated & (~mask)
    if border.any():
        out[dilated] = out[border].mean(axis=0)
    kernel = np.array([[0.07, 0.18, 0.07], [0.18, 0.0, 0.18], [0.07, 0.18, 0.07]], dtype=np.float32)
    for _ in range(iterations):
        for c in range(3):
            smoothed = ndimage.convolve(out[:, :, c], kernel, mode="nearest")
            out[:, :, c][dilated] = smoothed[dilated]
    return np.clip(out, 0, 255).astype(np.uint8)


def _extract_foreground_mask(padded_rgb: np.ndarray) -> np.ndarray:
    """Extract clean character silhouette from solid white background without leaking into white Santa fur."""
    r = padded_rgb[:, :, 0].astype(np.float32)
    g = padded_rgb[:, :, 1].astype(np.float32)
    b = padded_rgb[:, :, 2].astype(np.float32)
    # Near-white background candidates (low saturation, high brightness)
    spread = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    bg_cand = (r > 228) & (g > 228) & (b > 228) & (spread < 24)

    # Floodfill from all 4 outer padded borders so interior white fur/pom-pom/collar stay 100% protected!
    labels, _ = ndimage.label(bg_cand)
    border_labels = set(
        np.unique(np.concatenate([labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]]))
    ) - {0}
    exterior = np.isin(labels, list(border_labels))
    fg = ~exterior
    fg = ndimage.binary_fill_holes(fg)

    # Keep only main connected component (character silhouette)
    cc_labels, cc_num = ndimage.label(fg)
    if cc_num > 1:
        sizes = ndimage.sum(fg, cc_labels, range(1, cc_num + 1))
        fg = cc_labels == (int(np.argmax(sizes)) + 1)
    return fg


def _hip_boundary_x(y_unpadded: np.ndarray) -> np.ndarray:
    """Hip dark ink contour separating the curled left tail from the lower-left body."""
    return np.interp(
        y_unpadded,
        [740, 760, 780, 800, 820, 840, 860, 880, 900, 920, 940, 960, 980, 1000, 1020],
        [205, 190, 175, 162, 150, 141, 133, 126, 122, 119, 117, 117, 119, 122, 104],
    )


def _to_clean_rgba(rgb: np.ndarray, mask: np.ndarray, ink_rgb: tuple[int, int, int] = (40, 22, 13)) -> np.ndarray:
    """Produce halo-free anti-aliased RGBA with slight inward alpha bevel and edge-fringe darkening."""
    dist_in = ndimage.distance_transform_edt(mask)
    dist_out = ndimage.distance_transform_edt(~mask)
    signed = dist_in - dist_out

    # Crisp anti-aliased edge slightly inset by 0.35px to eliminate JPEG white border fringe
    alpha_f = np.clip((signed - 0.35) / 1.45 + 0.5, 0.0, 1.0)

    out_rgb = rgb.astype(np.float32).copy()
    # Darken any bright semi-transparent rim pixels toward espresso ink so dark wallpapers show zero white halo
    lum = 0.299 * out_rgb[:, :, 0] + 0.587 * out_rgb[:, :, 1] + 0.114 * out_rgb[:, :, 2]
    rim = (signed > -1.0) & (signed < 2.2) & (lum > 110.0)
    if rim.any():
        blend = np.clip((2.2 - signed[rim]) / 2.6, 0.0, 1.0) * 0.85
        for c in range(3):
            out_rgb[:, :, c][rim] = out_rgb[:, :, c][rim] * (1.0 - blend) + ink_rgb[c] * blend

    return np.dstack([np.clip(out_rgb, 0, 255).astype(np.uint8), np.clip(alpha_f * 255.0, 0, 255).astype(np.uint8)])


def _make_christmas_paws() -> tuple[Image.Image, Image.Image]:
    """Create crisp high-DPI short chubby apricot Shiba paws wearing miniature Santa fur wrist cuffs."""
    ss = 4
    w, h = 140 * ss, 150 * ss

    fur_col = (248, 179, 83)
    cream_col = (253, 245, 232)
    santa_red = (198, 42, 40)
    fluff_white = (254, 252, 248)
    ink = (40, 22, 13, 255)
    pad_pink = (228, 150, 138, 255)

    def _draw_santa_cuff(draw: ImageDraw.ImageDraw, top_y: int) -> None:
        # Crimson cuff sleeve above the wrist
        draw.rounded_rectangle(
            [31 * ss, top_y * ss, 109 * ss, (top_y + 26) * ss],
            radius=10 * ss,
            fill=(*santa_red, 255),
            outline=ink,
            width=8 * ss,
        )
        # Fluffy white scalloped Santa fur trim band around wrist
        scallop_y = (top_y + 22) * ss
        draw.rounded_rectangle(
            [27 * ss, scallop_y - 10 * ss, 113 * ss, scallop_y + 11 * ss],
            radius=10 * ss,
            fill=(*fluff_white, 255),
            outline=ink,
            width=8 * ss,
        )
        # Soft interior puff circles to give fluffy trim silhouette without clutter
        for cx in (39, 55, 70, 85, 101):
            draw.ellipse(
                [(cx - 9) * ss, scallop_y - 7 * ss, (cx + 9) * ss, scallop_y + 8 * ss],
                fill=(*fluff_white, 255),
            )

    # --- 1. PAW DOWN ---
    im_down = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im_down)

    # Stubby apricot upper wrist
    d.ellipse([38 * ss, 14 * ss, 102 * ss, 56 * ss], fill=(*fur_col, 255))
    d.polygon(
        [(38 * ss, 32 * ss), (102 * ss, 32 * ss), (108 * ss, 86 * ss), (32 * ss, 86 * ss)],
        fill=(*fur_col, 255),
    )
    for x0, y0, x1, y1 in ((35 * ss, 54 * ss, 31 * ss, 84 * ss), (105 * ss, 54 * ss, 109 * ss, 84 * ss)):
        d.line([(x0, y0), (x1, y1)], fill=ink, width=9 * ss)
        d.ellipse([x0 - 4 * ss, y0 - 4 * ss, x0 + 4 * ss, y0 + 4 * ss], fill=ink)

    # Plump 3-toed cream mitten paw
    d.rounded_rectangle([18 * ss, 70 * ss, 122 * ss, 136 * ss], radius=31 * ss, fill=(*cream_col, 255), outline=ink, width=9 * ss)
    d.ellipse([33 * ss, 64 * ss, 107 * ss, 100 * ss], fill=(*cream_col, 255))

    # Cute Santa sleeve cuff right above the paw!
    _draw_santa_cuff(d, top_y=30)

    # Two curved toe clefts at bottom creating 3 plump toes
    d.arc([43 * ss, 102 * ss, 61 * ss, 140 * ss], start=165, end=275, fill=ink, width=7 * ss)
    d.arc([79 * ss, 102 * ss, 97 * ss, 140 * ss], start=265, end=15, fill=ink, width=7 * ss)

    paw_down = im_down.resize((140, 150), Image.Resampling.LANCZOS)

    # --- 2. PAW UP ---
    im_up = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    du = ImageDraw.Draw(im_up)

    du.ellipse([39 * ss, 12 * ss, 101 * ss, 54 * ss], fill=(*fur_col, 255))
    du.polygon(
        [(39 * ss, 30 * ss), (101 * ss, 30 * ss), (105 * ss, 74 * ss), (35 * ss, 74 * ss)],
        fill=(*fur_col, 255),
    )
    _draw_santa_cuff(du, top_y=20)

    # Plump raised round paw palm facing viewer
    du.ellipse([20 * ss, 48 * ss, 120 * ss, 134 * ss], fill=(*cream_col, 255), outline=ink, width=9 * ss)
    du.ellipse([48 * ss, 88 * ss, 92 * ss, 120 * ss], fill=pad_pink)
    du.ellipse([35 * ss, 65 * ss, 53 * ss, 85 * ss], fill=pad_pink)
    du.ellipse([61 * ss, 58 * ss, 79 * ss, 79 * ss], fill=pad_pink)
    du.ellipse([87 * ss, 65 * ss, 105 * ss, 85 * ss], fill=pad_pink)

    paw_up = im_up.resize((140, 150), Image.Resampling.LANCZOS)
    return paw_down, paw_up


def build_christmas_shiba_skin(raw_source: Path | None = None) -> Path:
    """Build skins/christmas_shiba/ pack and archive the source image under skins/_sources/."""
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    PACK_DIR.mkdir(parents=True, exist_ok=True)

    src_path = Path(raw_source) if raw_source is not None else ARCHIVED_SOURCE
    if raw_source is not None and src_path.resolve() != ARCHIVED_SOURCE.resolve():
        shutil.copyfile(src_path, ARCHIVED_SOURCE)

    im = Image.open(src_path).convert("RGB")
    raw_arr = np.array(im)
    h0, w0, _ = raw_arr.shape

    # Pad all 4 edges with pure white so exterior floodfill cleanly wraps the entire silhouette
    padded = np.full((h0 + 2 * PAD, w0 + 2 * PAD, 3), 255, dtype=np.uint8)
    padded[PAD : PAD + h0, PAD : PAD + w0] = raw_arr
    ph, pw, _ = padded.shape

    full_mask = _extract_foreground_mask(padded)
    lum = 0.299 * padded[:, :, 0] + 0.587 * padded[:, :, 1] + 0.114 * padded[:, :, 2]

    yy, xx = np.indices((ph, pw))
    y_raw = yy - PAD
    x_raw = xx - PAD

    # 1. Separate wagging curled tail on lower-left hip (keep rounded tail top arch, exclude hip stroke)
    hip_x = _hip_boundary_x(y_raw)
    in_tail_band = (y_raw >= 744) & (y_raw <= 1024)
    tail_only = full_mask & in_tail_band & (x_raw < hip_x - 6.5)

    # Extend tail pivot lobe slightly behind body hip so wagging rotation never shows a gap
    tail_pivot_raw_x, tail_pivot_raw_y = 132.0, 955.0
    tail_lobe = ((x_raw - tail_pivot_raw_x) ** 2 / (24.0**2) + (y_raw - tail_pivot_raw_y) ** 2 / (54.0**2)) <= 1.0
    tail_mask = tail_only | (full_mask & tail_lobe & (x_raw < 156))

    tail_rgb = padded.copy()
    lobe_extra = tail_mask & (~tail_only)
    tail_rgb[lobe_extra] = np.array([245, 179, 89], dtype=np.uint8)

    # Body mask removes tail exterior left of the hip's outer black stroke
    body_mask = full_mask & (~(in_tail_band & (x_raw < hip_x - 5.5)))

    # 2. Trim bottom-center static resting front paws cleanly into a sitting belly curve (keep both hind bean-paws!)
    # Left hind paw ends around x_raw=262; right hind paw starts around x_raw=782
    belly_bottom_y = 1098.0 + 18.0 * np.sin(np.clip((x_raw - 262.0) / 520.0, 0.0, 1.0) * np.pi)
    front_paw_cut = (x_raw > 266) & (x_raw < 782) & (y_raw > belly_bottom_y)
    body_mask = body_mask & (~front_paw_cut)

    # Heal inner front-leg contour strokes & cream paw tops above belly_bottom_y so chest looks smooth behind desk
    body_happy_rgb = padded.copy()
    leg_heal = (
        (x_raw > 278)
        & (x_raw < 774)
        & (y_raw > 955)
        & (y_raw <= belly_bottom_y + 4)
        & ((lum < 120) | ((y_raw > 1068) & (lum > 226)))
    )
    body_happy_rgb = _inpaint_mask(body_happy_rgb, leg_heal, iterations=60)

    # Clean matching espresso-ink bottom belly rim along belly_bottom_y
    belly_rim = (
        (x_raw >= 266)
        & (x_raw <= 782)
        & (y_raw >= belly_bottom_y - 9.0)
        & (y_raw <= belly_bottom_y)
        & body_mask
    )
    body_happy_rgb[belly_rim] = np.array([40, 22, 13], dtype=np.uint8)

    # 3. Create eyeless variant by inpainting ONLY the two black '^ ^' eye strokes cleanly
    left_eye_box = (x_raw >= 378) & (x_raw <= 478) & (y_raw >= 368) & (y_raw <= 422)
    right_eye_box = (x_raw >= 612) & (x_raw <= 698) & (y_raw >= 312) & (y_raw <= 368)
    eye_ink = ndimage.binary_dilation((left_eye_box | right_eye_box) & (lum < 175), structure=_disk(4))
    body_eyeless_rgb = _inpaint_mask(body_happy_rgb, eye_ink, iterations=120)

    # 4. Export high-DPI anti-aliased RGBA sprites
    target_w = int(round(pw * ASSET_SCALE))
    target_h = int(round(ph * ASSET_SCALE))

    for name, rgb_img, m_img in (
        ("body_happy.png", body_happy_rgb, body_mask),
        ("body_eyeless.png", body_eyeless_rgb, body_mask),
        ("tail.png", tail_rgb, tail_mask),
    ):
        rgba = _to_clean_rgba(rgb_img, m_img)
        Image.fromarray(rgba, "RGBA").resize((target_w, target_h), Image.Resampling.LANCZOS).save(PACK_DIR / name)

    paw_down, paw_up = _make_christmas_paws()
    paw_down.save(PACK_DIR / "paw_down.png")
    paw_up.save(PACK_DIR / "paw_up.png")

    # 5. Compute exact canvas rig coordinates from detected anatomical anchors
    def to_canvas(rx: float, ry: float) -> list[float]:
        cx = SHIBA_X + ((rx + PAD) / pw) * SHIBA_W
        cy = SHIBA_Y + ((ry + PAD) / ph) * SHIBA_H
        return [round(cx, 2), round(cy, 2)]

    left_eye_c = to_canvas(427.2, 392.3)
    right_eye_c = to_canvas(653.0, 335.5)
    head_tilt_deg = round(math.degrees(math.atan2(right_eye_c[1] - left_eye_c[1], right_eye_c[0] - left_eye_c[0])), 2)
    pet_head_c = to_canvas(540.0, 355.0)
    tail_pivot_c = to_canvas(tail_pivot_raw_x, tail_pivot_raw_y)
    left_wrist_c = to_canvas(398.0, 998.0)
    right_wrist_c = to_canvas(688.0, 992.0)

    skin_meta = {
        "id": "christmas_shiba",
        "label": "经典黄柴 · 圣诞限定",
        "coat": "red",
        "eye_mode": "classic",
        "arm_mode": "paw",
        "ink_color": "#28160D",
        "mousepad_color": "#2C5E40",
        "mousepad_trim_color": "#F7E4B6",
        "keyboard_theme": "christmas",
        "tray_crop_box": [0.06, 0.0, 0.88, 0.56],
        "assets": {
            "body_happy": "body_happy.png",
            "body_eyeless": "body_eyeless.png",
            "paw_down": "paw_down.png",
            "paw_up": "paw_up.png",
            "tail": "tail.png",
        },
        "rig": {
            "shiba_x": SHIBA_X,
            "shiba_y": SHIBA_Y,
            "shiba_w": SHIBA_W,
            "shiba_h": SHIBA_H,
            "pivot": [206.0, 250.0],
            "left_eye": left_eye_c,
            "right_eye": right_eye_c,
            "head_tilt_deg": head_tilt_deg,
            "eye_scale": 0.96,
            "pet_head": pet_head_c,
            "pet_rx": 68.0,
            "pet_ry": 60.0,
            "left_wrist": left_wrist_c,
            "right_wrist": right_wrist_c,
            "tail_pivot": tail_pivot_c,
            "paw_scale": 1.0,
        },
    }
    (PACK_DIR / "skin.json").write_text(json.dumps(skin_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return PACK_DIR


if __name__ == "__main__":
    default_raw = Path(
        r"C:\Users\Jack\.gemini\antigravity\brain\cdbae678-74ee-4cb9-8df8-60d4f43a064e\raw_v2_christmas_shiba_1796521746371.jpg"
    )
    out = build_christmas_shiba_skin(default_raw if default_raw.is_file() else None)
    print("Built Christmas Shiba skin pack in:", out)
