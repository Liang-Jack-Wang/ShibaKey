"""Extract and rig clean high-DPI transparent sprite layers from 参考/角色图案/柴犬.jpg."""

from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage


REF_IMAGE_PATH = Path(__file__).resolve().parent.parent / "参考" / "角色图案" / "柴犬.jpg"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"

# Original crop window in 1080x1920 space
CROP_X0 = 70
CROP_Y0 = 415
CROP_X1 = 985
CROP_Y1 = 1585
ASSET_SCALE = 0.44  # 915x1170 -> ~403x515 high-DPI retina sprite


def _disk(radius: int) -> np.ndarray:
    yy, xx = np.ogrid[-radius : radius + 1, -radius : radius + 1]
    return (xx * xx + yy * yy) <= radius * radius


def _inpaint_mask(rgb: np.ndarray, mask: np.ndarray, iterations: int = 80) -> np.ndarray:
    """Smooth harmonic inpainting of small ink regions using surrounding fur colors."""
    out = rgb.astype(np.float32).copy()
    dilated = ndimage.binary_dilation(mask, structure=_disk(3))
    border = dilated & (~mask)
    if border.any():
        mean_col = out[border].mean(axis=0)
        out[dilated] = mean_col
    kernel = np.array([[0.07, 0.18, 0.07], [0.18, 0.0, 0.18], [0.07, 0.18, 0.07]], dtype=np.float32)
    for _ in range(iterations):
        for c in range(3):
            smoothed = ndimage.convolve(out[:, :, c], kernel, mode="nearest")
            out[:, :, c][dilated] = smoothed[dilated]
    return np.clip(out, 0, 255).astype(np.uint8)


def _extract_clean_shiba(arr: np.ndarray) -> np.ndarray:
    """Return boolean mask of the full Shiba silhouette without floor shadow or background."""
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    ink = lum < 92

    disk7 = _disk(7)
    dilated = ndimage.binary_dilation(ink, structure=disk7)
    filled = ndimage.binary_fill_holes(dilated)
    labels, num = ndimage.label(filled)
    sizes = ndimage.sum(filled, labels, range(1, num + 1))
    main_cc = labels == (int(np.argmax(sizes)) + 1)

    mask = ndimage.binary_erosion(main_cc, structure=disk7) | (ink & main_cc)

    # Remove tiny floor shadow wedges below y=1520 that aren't inside closed paw outlines
    # Specifically the small shadow triangle under left hind paw (x<185, y>1518) and between left hind & front paw
    bg_tan = (
        (arr[:, :, 0] > 195)
        & (arr[:, :, 1] > 170)
        & (arr[:, :, 1] < 218)
        & (arr[:, :, 2] > 155)
        & (lum > 110)
    )
    yy, xx = np.indices(mask.shape)
    floor_wedge = (
        ((xx < 180) & (yy > 1515) & (lum > 95))
        | ((xx > 295) & (xx < 395) & (yy > 1532) & bg_tan)
    )
    mask = mask & (~floor_wedge)

    labels2, num2 = ndimage.label(mask)
    sizes2 = ndimage.sum(mask, labels2, range(1, num2 + 1))
    mask = labels2 == (int(np.argmax(sizes2)) + 1)
    mask = ndimage.binary_fill_holes(mask)
    return mask


def _hip_boundary_x(y: np.ndarray) -> np.ndarray:
    """Approximate x coordinate of the black hip contour separating tail (left) from body (right)."""
    # From (222, 1210) -> (193, 1320) -> (194, 1415) -> (162, 1455)
    return np.interp(
        y,
        [1200, 1255, 1325, 1395, 1425, 1465],
        [226, 204, 192, 194, 180, 150],
    )


def _recolor_coat(rgba: np.ndarray, coat: str) -> np.ndarray:
    """Generate authentic Black-Shiba or White-Shiba sprite variant preserving bandana, blush, and ink."""
    if coat == "red":
        return rgba.copy()

    out = rgba.astype(np.float32).copy()
    r, g, b, a = out[:, :, 0], out[:, :, 1], out[:, :, 2], out[:, :, 3]
    vis = a > 10

    # Identify warm apricot/orange fur pixels (high R, medium-high G, lower B, not pink blush/tongue/pads, not navy bandana)
    warmness = r - b
    red_vs_green = r - g
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # Apricot fur in 柴犬.jpg (including darker hip shading strokes!) has high R-B and G>B,
    # whereas pink pads/blush/tongue have G nearly equal to B (g - b < 20) and R much higher than G.
    g_minus_b = g - b
    fur_weight = (
        np.clip((warmness - 52.0) / 36.0, 0.0, 1.0)
        * np.clip((g_minus_b - 23.0) / 20.0, 0.0, 1.0)
        * np.clip((lum - 70.0) / 42.0, 0.0, 1.0)
    )
    fur_weight = ndimage.gaussian_filter(fur_weight, sigma=1.0) * vis

    if coat == "black":
        # Charcoal black coat (#3E3B43) preserving shading variations
        shade = np.clip(lum / 195.0, 0.55, 1.15)
        nr = 62.0 * shade
        ng = 59.0 * shade
        nb = 68.0 * shade
    else:  # "white"
        # Warm cream-biscuit white Shiba (#FAF3E6)
        shade = np.clip((lum - 140.0) / 70.0, -0.4, 0.5)
        nr = np.clip(248.0 + shade * 14.0, 224.0, 255.0)
        ng = np.clip(239.0 + shade * 15.0, 212.0, 252.0)
        nb = np.clip(224.0 + shade * 16.0, 195.0, 244.0)

    out[:, :, 0] = r * (1.0 - fur_weight) + nr * fur_weight
    out[:, :, 1] = g * (1.0 - fur_weight) + ng * fur_weight
    out[:, :, 2] = b * (1.0 - fur_weight) + nb * fur_weight
    return np.clip(out, 0, 255).astype(np.uint8)


def _make_paw_sprites() -> dict[str, Image.Image]:
    """Create crisp hand-drawn style short chubby Shiba paws (down-slap & raised pink-pad)."""
    # Supersample 4x -> final 140x150 RGBA (matches ASSET_SCALE=0.44 retina resolution)
    ss = 4
    w, h = 140 * ss, 150 * ss

    coat_styles = {
        "red": ((241, 181, 121), (218, 152, 92), (251, 242, 228)),
        "black": ((64, 61, 70), (218, 154, 96), (251, 242, 228)),
        "white": ((248, 239, 224), (233, 219, 198), (254, 251, 245)),
    }
    ink = (20, 15, 12, 255)
    pad_pink = (224, 154, 142, 255)

    out_images: dict[str, Image.Image] = {}

    for coat, (fur_col, wrist_col, cream_col) in coat_styles.items():
        # --- 1. PAW DOWN (short chubby 3-toed cream dumpling paw slapping down!) ---
        im_down = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im_down)

        # Short stubby puppy wrist (compact ~1:1 proportion so arms never look long!)
        d.ellipse([38 * ss, 16 * ss, 102 * ss, 58 * ss], fill=(*fur_col, 255))
        leg_poly = [
            (38 * ss, 34 * ss),
            (102 * ss, 34 * ss),
            (108 * ss, 86 * ss),
            (32 * ss, 86 * ss),
        ]
        d.polygon(leg_poly, fill=(*fur_col, 255))
        if coat == "black":
            d.ellipse([33 * ss, 60 * ss, 107 * ss, 98 * ss], fill=(*wrist_col, 255))

        # Short Side ink contours starting near lower wrist (rounded cap) so chest blend is seamless!
        for x0, y0, x1, y1 in ((35 * ss, 52 * ss, 31 * ss, 84 * ss), (105 * ss, 52 * ss, 109 * ss, 84 * ss)):
            d.line([(x0, y0), (x1, y1)], fill=ink, width=9 * ss)
            d.ellipse([x0 - 4 * ss, y0 - 4 * ss, x0 + 4 * ss, y0 + 4 * ss], fill=ink)

        # Wide squishy 3-toed cream mitten paw (exact silhouette of 柴犬.jpg front paw!)
        paw_box = [18 * ss, 70 * ss, 122 * ss, 136 * ss]
        d.rounded_rectangle(paw_box, radius=31 * ss, fill=(*cream_col, 255), outline=ink, width=9 * ss)
        # Seamless cream overlap blending top of mitten into wrist
        d.ellipse([33 * ss, 64 * ss, 107 * ss, 100 * ss], fill=(*cream_col, 255))

        # Two cute curved toe clefts at bottom creating 3 plump toes
        d.arc([43 * ss, 102 * ss, 61 * ss, 140 * ss], start=165, end=275, fill=ink, width=7 * ss)
        d.arc([79 * ss, 102 * ss, 97 * ss, 140 * ss], start=265, end=15, fill=ink, width=7 * ss)

        out_images[f"paw_down_{coat}"] = im_down.resize((140, 150), Image.Resampling.LANCZOS)

        # --- 2. PAW UP (lifted short puppy paw tilted up showing adorable pink palm pad & 3 toe beans!) ---
        im_up = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        du = ImageDraw.Draw(im_up)

        du.ellipse([39 * ss, 14 * ss, 101 * ss, 56 * ss], fill=(*fur_col, 255))
        du.polygon(
            [(39 * ss, 32 * ss), (101 * ss, 32 * ss), (105 * ss, 78 * ss), (35 * ss, 78 * ss)],
            fill=(*fur_col, 255),
        )
        for x0, y0, x1, y1 in ((37 * ss, 48 * ss, 35 * ss, 74 * ss), (103 * ss, 48 * ss, 105 * ss, 74 * ss)):
            du.line([(x0, y0), (x1, y1)], fill=ink, width=9 * ss)
            du.ellipse([x0 - 4 * ss, y0 - 4 * ss, x0 + 4 * ss, y0 + 4 * ss], fill=ink)

        # Plump raised round paw palm facing viewer/down-front
        du.ellipse([20 * ss, 46 * ss, 120 * ss, 134 * ss], fill=(*cream_col, 255), outline=ink, width=9 * ss)

        # Cute dusty-pink central palm pad + 3 pink toe beans (matching 柴犬.jpg hind paw pads!)
        du.ellipse([48 * ss, 86 * ss, 92 * ss, 118 * ss], fill=pad_pink)
        du.ellipse([35 * ss, 63 * ss, 53 * ss, 83 * ss], fill=pad_pink)
        du.ellipse([61 * ss, 56 * ss, 79 * ss, 77 * ss], fill=pad_pink)
        du.ellipse([87 * ss, 63 * ss, 105 * ss, 83 * ss], fill=pad_pink)

        out_images[f"paw_up_{coat}"] = im_up.resize((140, 150), Image.Resampling.LANCZOS)

    return out_images


def build_all_assets(out_dir: Path = ASSETS_DIR) -> None:
    """Extract, rig, and save all high-DPI Shiba sprite layers."""
    out_dir.mkdir(parents=True, exist_ok=True)
    im = Image.open(REF_IMAGE_PATH).convert("RGB")
    arr = np.array(im)

    full_mask = _extract_clean_shiba(arr)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    # Separate tail mask on the left of the black hip boundary
    yy, xx = np.indices(full_mask.shape)
    hip_x = _hip_boundary_x(yy)
    in_tail_band = (yy >= 1200) & (yy <= 1462)
    tail_only = full_mask & in_tail_band & (xx < hip_x)

    # Extend tail root slightly right under the body hip so rotation never exposes a seam
    tail_pivot_lobe = ((xx - 208) ** 2 / (28.0**2) + (yy - 1375) ** 2 / (62.0**2)) <= 1.0
    tail_mask = tail_only | (full_mask & tail_pivot_lobe & (xx < 236))

    # Build tail RGB (fill pivot lobe with warm apricot tail shade so no hip black line leaks out when wagging)
    tail_rgb = arr.copy()
    lobe_extra = tail_mask & (~tail_only)
    tail_rgb[lobe_extra] = np.array([232, 174, 118], dtype=np.uint8)

    # Body mask removes the external tail pixels left of the hip's outer black edge
    hip_outer_x = hip_x - 6.0
    body_mask = full_mask & (~(in_tail_band & (xx < hip_outer_x)))

    # Remove the two static front paws at bottom center (x=355..866, y>1445) into a clean sitting belly curve
    # Keep left hind bean-paw (x <= 355) and right hind bean-paw (x >= 866) 100% intact!
    belly_bottom_y = 1488.0 + 18.0 * np.sin(np.clip((xx - 355.0) / 511.0, 0.0, 1.0) * np.pi)
    front_paw_cut = (xx > 356) & (xx < 866) & (yy > belly_bottom_y)
    body_mask = body_mask & (~front_paw_cut)

    # Heal the front-leg ink lines & cream paw tops above belly_bottom_y (x=362..862, y=1355..1495)
    body_happy_rgb = arr.copy()
    leg_ink_heal = (
        (xx > 368)
        & (xx < 858)
        & (yy > 1345)
        & (yy <= belly_bottom_y + 4)
        & ((lum < 115) | ((yy > 1455) & (lum > 232)))
    )
    body_happy_rgb = _inpaint_mask(body_happy_rgb, leg_ink_heal, iterations=65)

    # Draw a clean matching black ink bottom belly contour along belly_bottom_y (x=356..865)
    belly_rim = (
        (xx >= 356)
        & (xx <= 865)
        & (yy >= belly_bottom_y - 9.5)
        & (yy <= belly_bottom_y)
        & body_mask
    )
    body_happy_rgb[belly_rim] = np.array([20, 15, 12], dtype=np.uint8)

    # Create eyeless variant by inpainting ONLY the two black '^ ^' eye strokes cleanly
    left_eye_box = (xx >= 442) & (xx <= 558) & (yy >= 740) & (yy <= 812)
    right_eye_box = (xx >= 680) & (xx <= 790) & (yy >= 690) & (yy <= 770)
    eye_ink = ndimage.binary_dilation((left_eye_box | right_eye_box) & (lum < 170), structure=_disk(3))
    body_eyeless_rgb = _inpaint_mask(body_happy_rgb, eye_ink, iterations=110)

    def to_cropped_rgba(rgb_src: np.ndarray, m_src: np.ndarray) -> np.ndarray:
        alpha_f = ndimage.gaussian_filter(m_src.astype(np.float32), sigma=0.8)
        alpha_f = np.clip((alpha_f - 0.15) / 0.75, 0.0, 1.0)
        rgba_full = np.dstack([rgb_src, (alpha_f * 255).astype(np.uint8)])
        return rgba_full[CROP_Y0:CROP_Y1, CROP_X0:CROP_X1]

    tail_rgba_base = to_cropped_rgba(tail_rgb, tail_mask)
    happy_rgba_base = to_cropped_rgba(body_happy_rgb, body_mask)
    eyeless_rgba_base = to_cropped_rgba(body_eyeless_rgb, body_mask)

    target_w = int(round((CROP_X1 - CROP_X0) * ASSET_SCALE))
    target_h = int(round((CROP_Y1 - CROP_Y0) * ASSET_SCALE))

    for coat in ("red", "black", "white"):
        for prefix, base_rgba in (
            ("tail", tail_rgba_base),
            ("body_happy", happy_rgba_base),
            ("body_eyeless", eyeless_rgba_base),
        ):
            recolored = _recolor_coat(base_rgba, coat)
            im_out = Image.fromarray(recolored, "RGBA").resize((target_w, target_h), Image.Resampling.LANCZOS)
            im_out.save(out_dir / f"{prefix}_{coat}.png")

    for name, paw_im in _make_paw_sprites().items():
        paw_im.save(out_dir / f"{name}.png")


if __name__ == "__main__":
    build_all_assets()
    print("Assets generated in:", ASSETS_DIR)
