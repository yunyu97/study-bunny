"""
Builds the side-view hop frames from art/hop_sheet.webp (a 2 x 2 sheet: crouch,
push-off, mid-air, landing - all facing right).

* Splits the sheet, cuts each bunny out of the white background (border flood fill),
  removes the floor shadow / dust with hand-traced paw outlines.
* Scale: the four frames already share one scale (their eyes measure within 1.5 %);
  SIDE_SCALE makes the side bunny's head and sweater the same on-screen size as the
  front-view puppet.
* Floor: every frame is placed on the same floor line. On the ground frames it is the
  bottom of the paws; for the mid-air frame it comes from its floor shadow, offset the
  same way as in the landing frames, so the bunny really is ~40 px up in the air.

Writes sprites/side_1..4.png and sprites/side.json.   Usage: python prepare_side_sprites.py
"""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SHEET = HERE / "art" / "hop_sheet.webp"
OUT = HERE / "sprites"
SIDE_SCALE = 0.43          # panel px -> screen px (front puppet uses 0.22 of a 2.2x larger image)

# Bottom edge of the paws, in panel coordinates: (row below which it applies, outline).
PAW_EDGE = {
    1: (448, [(262, 452), (266, 463), (274, 471), (290, 476), (320, 478), (355, 478), (380, 476), (393, 470),
              (400, 467), (415, 470), (440, 470), (458, 465), (465, 456), (466, 440)]),
    2: (412, [(164, 420), (165, 440), (172, 456), (186, 467), (205, 472), (220, 471), (232, 462), (250, 452),
              (268, 440), (282, 428), (290, 415)]),
    4: (445, [(232, 447), (235, 455), (248, 459), (258, 463), (264, 472), (280, 479), (300, 482), (345, 482),
              (380, 479), (398, 470), (420, 471), (455, 472), (485, 468), (500, 458), (505, 440)]),
}
# extra floor/dust to drop, as polygons (panel coords)
DROP = {4: [[(0, 458), (300, 458), (291, 462), (287, 470), (289, 477), (297, 483), (300, 506), (0, 506)]]}


def split(sheet):
    H, W = sheet.shape[:2]
    my, mx = H // 2, W // 2
    return [sheet[3:my - 2, 3:mx - 2], sheet[3:my - 2, mx + 3:W - 3],
            sheet[my + 3:H - 3, 3:mx - 2], sheet[my + 3:H - 3, mx + 3:W - 3]]


def cutout(img):
    f = img.astype(np.int16)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mu = cv2.blur(g, (7, 7))
    sd = np.sqrt(np.maximum(cv2.blur(g * g, (7, 7)) - mu * mu, 0))
    sat = f.max(2) - f.min(2)
    bgish = ((f.min(2) >= 246) | ((sd < 2.0) & (f.min(2) >= 200) & (sat < 10))).astype(np.uint8)
    n, lab = cv2.connectedComponents(bgish, connectivity=4)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    fg = (~np.isin(lab, list(border))).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = largest(fg)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(fg, cnts, -1, 1, -1)
    band = cv2.dilate(fg, np.ones((5, 5), np.uint8)) - cv2.erode(fg, np.ones((5, 5), np.uint8))
    dist = np.clip((252 - f.min(2)) / 20.0, 0, 1)
    alpha = np.where(band > 0, np.maximum(dist * fg, cv2.erode(fg, np.ones((3, 3), np.uint8))), fg)
    alpha = cv2.GaussianBlur(alpha.astype(np.float32), (3, 3), 0)
    # floor line from the soft shadow (darkest shadow row in the lower half)
    sh = ((f.min(2) < 246) & (fg == 0) & (sat < 10)).astype(np.float32)
    rows = sh.sum(1)
    shadow_row = int(np.argmax(rows[len(rows) // 2:]) + len(rows) // 2)
    return alpha, shadow_row


def largest(m):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n <= 1:
        return m.astype(np.uint8)
    return (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)


def trim_paws(alpha, i):
    H, W = alpha.shape
    if i in PAW_EDGE:
        top, pts = PAW_EDGE[i]
        xs = np.array([p[0] for p in pts], float)
        ys = np.array([p[1] for p in pts], float)
        limit = np.full(W, -1.0)
        inside = (np.arange(W) >= xs.min()) & (np.arange(W) <= xs.max())
        limit[inside] = np.interp(np.arange(W)[inside], xs, ys)
        yy = np.arange(H)[:, None]
        keep = (yy <= top) | ((limit[None, :] >= 0) & (yy <= limit[None, :]))
        alpha = alpha * cv2.GaussianBlur(keep.astype(np.float32), (0, 0), 0.9)
    for poly in DROP.get(i, []):
        m = np.ones((H, W), np.uint8)
        cv2.fillPoly(m, [np.array(poly, np.int32)], 0)
        alpha = alpha * cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.0)
    return alpha * largest(alpha > 0.12)


def main():
    sheet = np.array(Image.open(SHEET).convert("RGB"))[..., ::-1].copy()
    frames, floors = [], {}
    for i, panel in enumerate(split(sheet), 1):
        alpha, shadow_row = cutout(panel)
        alpha = trim_paws(alpha, i)
        bottom = int(np.where(alpha.max(1) > 0.5)[0].max())
        frames.append((panel, alpha, shadow_row, bottom))
    # paws-to-shadow offset measured on the standing frames -> floor of the airborne one
    off = np.mean([frames[k][3] - frames[k][2] for k in (0, 3)])
    OUT.mkdir(exist_ok=True)
    meta = {"scale": SIDE_SCALE, "frames": []}
    for i, (panel, alpha, shadow_row, bottom) in enumerate(frames, 1):
        floor = bottom if i != 3 else int(round(shadow_row + off))
        a8 = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
        ys, xs = np.where(a8 > 4)
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        cv2.imwrite(str(OUT / f"side_{i}.png"), np.dstack([panel, a8])[y0:y1, x0:x1])
        # horizontal anchor: the body's centre of mass, so frames don't jitter sideways
        w = alpha[y0:y1, x0:x1]
        cx = float((w.sum(0) * np.arange(x1 - x0)).sum() / w.sum())
        meta["frames"].append({"file": f"side_{i}.png", "anchor": [round(cx, 1), int(floor - y0)],
                               "lift": int(floor - bottom)})
        print(f"side_{i}: {x1 - x0}x{y1 - y0}  anchor x {cx:.0f}  floor row {floor - y0}  "
              f"in the air by {floor - bottom} px")
    (OUT / "side.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
