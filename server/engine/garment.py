"""Cut a laid-flat garment out of a phone photo.

The capture screen asks for the item to sit inside an outline on a plain sheet or floor that
contrasts with it. That gives three things to lean on: the photo border is background, the
outline box says roughly where the item is, and the background is one fairly even colour.
"""
import cv2
import numpy as np
from PIL import Image, ImageOps

WORK = 900  # long side used for segmentation


def _bg_model(lab, border):
    px = lab[border > 0].reshape(-1, 3).astype(np.float32)
    med = np.median(px, axis=0)
    spread = np.median(np.abs(px - med), axis=0) + 1.0
    return med, spread


def extract(img: Image.Image, guide=None):
    """img: phone photo. guide: (x0, y0, x1, y1) fractions of the image the outline covered.

    Returns (cutout RGBA on transparent, cutout on white RGB, report dict)."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    W, H = img.size
    s = WORK / max(W, H)
    small = np.asarray(img.resize((round(W * s), round(H * s)), Image.LANCZOS))
    h, w = small.shape[:2]
    gx0, gy0, gx1, gy1 = guide or (0.06, 0.06, 0.94, 0.94)
    rect = (int(gx0 * w), int(gy0 * h), int((gx1 - gx0) * w), int((gy1 - gy0) * h))

    blur = cv2.GaussianBlur(small, (5, 5), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_RGB2LAB).astype(np.float32)

    border = np.zeros((h, w), np.uint8)
    b = max(4, int(0.03 * min(h, w)))
    border[:b], border[-b:], border[:, :b], border[:, -b:] = 1, 1, 1, 1
    # well outside the outline is background too
    mx, my = int(0.5 * rect[0]), int(0.5 * rect[1])
    outside = np.ones((h, w), np.uint8)
    outside[my:h - my, mx:w - mx] = 0
    border |= outside

    # the sheet's light drifts across a phone photo: fit a smooth surface to the background
    # only (each Lab channel), so a big garment cannot drag the estimate along with it
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn, yn = xx / w - 0.5, yy / h - 0.5
    basis = np.stack([np.ones_like(xn), xn, yn, xn * yn, xn ** 2, yn ** 2], -1)
    bsel = basis[border > 0]
    resid = np.empty_like(lab)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(bsel, lab[..., c][border > 0], rcond=None)
        resid[..., c] = lab[..., c] - basis @ coef
    # the sheet may have a different-coloured strip (floor) at an edge: robust spread
    mad = np.median(np.abs(resid[border > 0]), axis=0) + 1.0
    d_l = np.abs(resid[..., 0]) / max(mad[0] * 1.5, 3.0)
    d_ab = np.sqrt((resid[..., 1] ** 2 + resid[..., 2] ** 2)) / max(mad[1:].mean() * 1.5, 2.0)
    score = np.maximum(d_l, d_ab)

    # GrabCut seeded like its rect mode, but helped by the score: inside the outline anything
    # that differs from the sheet is probably the item
    inner = np.zeros((h, w), np.uint8)
    inner[rect[1]:rect[1] + rect[3], rect[0]:rect[0] + rect[2]] = 1
    gc = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    gc[(score > 3) & (inner > 0)] = cv2.GC_PR_FGD
    gc[(score > 8) & (inner > 0)] = cv2.GC_FGD
    gc[(border > 0) & (score < 3)] = cv2.GC_BGD
    gc[outside > 0] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(small, gc, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        pass
    m = np.isin(gc, [cv2.GC_FGD, cv2.GC_PR_FGD]).astype(np.uint8)

    # keep the item: the biggest blob, holes filled, edges smoothed
    n, lbl, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    nothing = {"ok": False, "problem": "Couldn't find the item. Use a plain background that contrasts with it."}
    if n <= 1:
        return None, None, nothing
    report = {"ok": False}
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    m = (lbl == i).astype(np.uint8)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    m = np.zeros_like(m)
    cv2.drawContours(m, cnts, -1, 1, cv2.FILLED)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)

    area = m.mean()
    if area == 0:  # only specks, which the smoothing removed
        return None, None, nothing
    x, y, bw, bh = cv2.boundingRect(m)
    touches = x <= b or y <= b or x + bw >= w - b or y + bh >= h - b
    report.update(area=round(float(area), 3), touches_edge=bool(touches))
    if area < 0.04:
        report["problem"] = "The item looks very small. Move closer so it fills the outline."
    elif area > 0.85 or touches:
        report["problem"] = "The item runs off the photo, or the background blends with it. Step back or use a contrasting sheet."
    else:
        report["ok"] = True

    # full-res mask, soft edge
    M = cv2.resize(m * 255, (W, H), interpolation=cv2.INTER_LINEAR)
    M = cv2.GaussianBlur(M, (0, 0), 1.2)
    full = np.asarray(img).astype(np.float32)
    # white balance from the sheet: assume it is neutral if it is close to grey
    bgpx = np.asarray(img.resize((w, h)))[border > 0].reshape(-1, 3).astype(np.float32)
    bgmean = np.median(bgpx, 0)
    if bgmean.min() > 120 and (bgmean.max() - bgmean.min()) < 40:
        full = np.clip(full * (bgmean.mean() / np.maximum(bgmean, 1)), 0, 255)
    X, Y, BW, BH = int(x / s), int(y / s), int(bw / s), int(bh / s)
    pad = int(0.04 * max(BW, BH))
    X0, Y0, X1, Y1 = max(0, X - pad), max(0, Y - pad), min(W, X + BW + pad), min(H, Y + BH + pad)
    rgba = np.dstack([full.astype(np.uint8), M])[Y0:Y1, X0:X1]
    cut = Image.fromarray(rgba, "RGBA")
    white = Image.new("RGB", cut.size, (255, 255, 255))
    white.paste(cut, mask=cut.split()[3])
    return cut, white, report
