"""
Builds the puppet parts for the bunny pet from art/bunny_ref.png.

1. Cuts the bunny out of its white background (flood fill from the border; the bunny
   itself is white, so a plain colour key would eat its fur).
2. Splits it into layers that the app moves separately: two ears, the head, two
   forearms, and the body (sweater, jeans, feet). Where a moving part covered the body,
   the body layer is filled in (inpainted) so moving the part never reveals a hole.
3. Writes sprites/*.png and sprites/rig.json (each part's offset and pivot).

Usage:  python prepare_bunny_sprites.py
"""
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
SRC = HERE / "art" / "bunny_ref.png"
OUT = HERE / "sprites"

# ---------------------------------------------------------------------------
# Part outlines, in the coordinates of the cropped cut-out (600 x 1201).
# They are deliberately generous at the outside: they are intersected with the
# cut-out's alpha, so only the inner boundaries (where parts meet) need care.
# ---------------------------------------------------------------------------
HEAD = [(150, 60), (200, 8), (300, -5), (400, 8), (452, 66), (470, 150), (466, 228), (432, 278),
        (372, 300), (300, 306), (226, 300), (166, 278), (132, 228), (126, 150)]
EAR_L = [(170, 30), (120, 0), (60, 30), (10, 120), (-10, 260), (-10, 400), (20, 470), (70, 485),
         (118, 470), (140, 410), (146, 330), (138, 270), (130, 200), (132, 140), (150, 80)]
EAR_R = [(430, 30), (480, 0), (540, 30), (590, 120), (610, 260), (610, 400), (580, 470), (530, 485),
         (482, 470), (460, 410), (454, 330), (462, 270), (470, 200), (468, 140), (450, 80)]
ARM_L = [(52, 704), (130, 704), (152, 760), (150, 900), (142, 958), (98, 964), (60, 940), (54, 860), (48, 760)]
ARM_R = [(548, 704), (470, 704), (448, 760), (450, 900), (458, 958), (502, 964), (540, 940), (546, 860), (552, 760)]
PIVOTS = {"head": (295, 292), "ear_l": (150, 70), "ear_r": (450, 70),
          "arm_l": (96, 712), "arm_r": (504, 712)}
# What really sits behind each moving part (filled in on the body layer, so moving
# the part never reveals a hole): the neck/collar behind the chin, the sweater shoulders
# behind the ears, and the edge of the jeans behind the forearms. Everywhere else
# behind a part is just background.
BEHIND = {
    "head": [(168, 244), (432, 244), (436, 312), (164, 312)],
    "ear_l": [(168, 282), (124, 296), (78, 336), (52, 392), (42, 470), (146, 474), (148, 300)],
    "ear_r": [(432, 282), (476, 296), (522, 336), (548, 392), (558, 470), (454, 474), (452, 300)],
    # cheek fur just behind each ear's inner edge, so a swinging ear never opens a gap
    "cheek_l": [(110, 96), (156, 96), (162, 290), (118, 290)],
    "cheek_r": [(490, 96), (444, 96), (438, 290), (482, 290)],
}
# Below the trouser hems only denim and the two paws are kept: that removes the floor
# shadow and the floor seen between the legs. Paws traced on a zoomed grid.
FLOOR_Y = 1040
PAWS = [
    [(155, 1100), (127, 1117), (110, 1140), (107, 1167), (120, 1183), (157, 1189), (197, 1188),
     (227, 1178), (250, 1161), (267, 1148), (272, 1136), (258, 1128), (200, 1108)],
    [(317, 1123), (330, 1147), (337, 1158), (360, 1178), (387, 1189), (430, 1191), (463, 1186),
     (487, 1171), (493, 1157), (484, 1133), (458, 1113), (450, 1105), (380, 1112)],
]
LEG_GAP = [(285, 905), (303, 905), (309, 1105), (279, 1105)]


def cutout(img):
    f = img.astype(np.int16)
    near = (f.min(2) >= 248).astype(np.uint8)
    n, lab = cv2.connectedComponents(near, connectivity=4)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    fg = (~np.isin(lab, list(border))).astype(np.uint8)
    n2, lab2, st, _ = cv2.connectedComponentsWithStats(fg)
    fg = (lab2 == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    band = cv2.dilate(fg, np.ones((5, 5), np.uint8)) - cv2.erode(fg, np.ones((5, 5), np.uint8))
    dist = np.clip((254 - f.min(2)) / 22.0, 0, 1)
    alpha = np.where(band > 0, np.maximum(dist, cv2.erode(fg, np.ones((3, 3), np.uint8))), fg).astype(np.float32)
    return cv2.GaussianBlur(alpha, (3, 3), 0)


def poly_mask(shape, pts, feather=1.2):
    m = np.zeros(shape, np.uint8)
    cv2.fillPoly(m, [np.array(pts, np.int32)], 255)
    return cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), feather) if feather else m.astype(np.float32) / 255


def main():
    img = cv2.imread(str(SRC))
    alpha = cutout(img)
    # same crop as the grid the outlines were traced on (the floor shadow is still part
    # of this cut-out, so its bounding box cannot be used for the crop)
    x0, y0, W, H = 243, 188, 600, 1205
    img = img[y0: y0 + H, x0: x0 + W]
    alpha = alpha[y0: y0 + H, x0: x0 + W]

    # floor: below the hems keep only denim and the traced paws; cut the gap between legs
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    denim = ((hsv[..., 1] > 45) & (hsv[..., 0] > 90) & (hsv[..., 0] < 130)).astype(np.uint8)
    denim = cv2.morphologyEx(denim, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    denim = cv2.GaussianBlur(denim.astype(np.float32), (0, 0), 1.0)
    paws = np.zeros((H, W), np.float32)
    for pts in PAWS:
        paws = np.maximum(paws, poly_mask((H, W), pts, 1.0))
    below = np.zeros((H, W), np.float32)
    below[FLOOR_Y:] = 1
    alpha = alpha * (1 - below) + np.minimum(alpha, np.maximum(denim, paws)) * below
    alpha = alpha * (1 - poly_mask((H, W), LEG_GAP, 1.0))

    parts = {"head": HEAD, "ear_l": EAR_L, "ear_r": EAR_R, "arm_l": ARM_L, "arm_r": ARM_R}
    # Parts and body share one hard cut line, so at rest they add up exactly to the
    # original (no see-through seams, no ghost outlines left on the body). The head is cut
    # out of the ears' outlines so the two never double up.
    cut = {k: (poly_mask((H, W), v, 0) > 0.5).astype(np.float32) for k, v in parts.items()}
    for k in ("ear_l", "ear_r", "arm_l", "arm_r"):
        cut[k] = cut[k] * (1 - cut["head"])
    # Overlap at the seams: once each layer is scaled down on screen, a shared hard edge
    # turns semi-transparent on both sides and the background shows through as a light
    # line. So parts drawn over the body (ears, head) reach 6 px past their cut, and the
    # body (drawn over the arms) keeps 6 px of the arms' edges.
    grow = lambda m: cv2.dilate(m, np.ones((13, 13), np.uint8))
    masks = {k: (grow(cut[k]) if k in ("head", "ear_l", "ear_r") else cut[k]) * alpha for k in parts}
    masks["ear_l"] *= 1 - cut["head"]                 # ears never double up with the head
    masks["ear_r"] *= 1 - cut["head"]

    # ---- body layer: everything that is not a moving part, plus the fills behind them ----
    part_any = np.zeros((H, W), np.float32)       # where a part actually has pixels
    part_area = np.zeros((H, W), np.float32)       # the parts' outlines (hard)
    for k in parts:
        part_any = np.maximum(part_any, masks[k])
        area = cut[k]
        if k in ("arm_l", "arm_r"):            # body overlaps the arms' edges (arms are behind)
            area = cv2.erode(area, np.ones((13, 13), np.uint8))
        part_area = np.maximum(part_area, area)
    fill = np.zeros((H, W), np.float32)
    for k, pts in BEHIND.items():
        fill = np.maximum(fill, poly_mask((H, W), pts, 2.0))
    fill = fill * part_any                                   # only where a part covers it
    # Fill texture: real sweater / denim copied from right next to each hidden area
    # (a smooth inpaint looks like a grey smear on this fuzzy knit). The neck behind the
    # chin is plain fur, so a normal inpaint is fine there.
    visible_body = (alpha > 0.5) & (part_any < 0.5)
    smooth = cv2.inpaint(img, ((~visible_body) * 255).astype(np.uint8), 9, cv2.INPAINT_TELEA)
    body_rgb = img.copy()
    shifts = {"head": None, "ear_l": (115, 0), "ear_r": (-115, 0), "cheek_l": (85, 0), "cheek_r": (-85, 0)}
    for k, pts in BEHIND.items():
        zone = (poly_mask((H, W), pts, 0) > 0.5) & (part_any > 0.02)
        zone = cv2.dilate(zone.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        if shifts[k] is None:
            body_rgb[zone] = smooth[zone]
            continue
        dx, dy = shifts[k]
        donor = np.roll(np.roll(img, -dy, axis=0), -dx, axis=1)
        body_rgb[zone] = donor[zone]
    body_alpha = np.maximum(alpha * (1 - part_area), fill)

    OUT.mkdir(exist_ok=True)
    rig = {"size": [W, H], "parts": {}}

    def save(name, rgb, a):
        a8 = (np.clip(a, 0, 1) * 255).astype(np.uint8)
        ys, xs = np.where(a8 > 4)
        bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        cv2.imwrite(str(OUT / f"{name}.png"), np.dstack([rgb, a8])[by0:by1, bx0:bx1])
        rig["parts"][name] = {"offset": [int(bx0), int(by0)],
                              "pivot": list(PIVOTS.get(name, (0, 0)))}

    save("body", body_rgb, body_alpha)
    for k in ("ear_l", "ear_r", "arm_l", "arm_r", "head"):
        save(k, img, masks[k])

    # face landmarks for the drawn overlays (blink / happy eyes / munching)
    rig["face"] = {"eye_l": [232, 147], "eye_r": [362, 147], "eye_r_size": [36, 34],
                   "mouth": [296, 236], "fur": [int(v) for v in img[112, 300][::-1]]}
    rig["ground"] = max(y for paw in PAWS for _, y in paw)     # bottom of the paws
    (OUT / "rig.json").write_text(json.dumps(rig, indent=1))
    print("parts:", {k: v["offset"] for k, v in rig["parts"].items()}, "size", W, H)


if __name__ == "__main__":
    main()
