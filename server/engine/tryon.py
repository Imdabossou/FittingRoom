"""Put garments on a person photo: crop to the body, run CatVTON, blend back only what changed."""
import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

from .automask import AutoMasker
from .catvton import CatVTON
from .masker import L

# our garment slots -> CatVTON's mask types
PART = {"upper": "upper", "outer": "outer", "lower": "lower", "dress": "overall"}

SIZE = (768, 1024)


def person_box(seg, w, h, slot="dress"):
    """3:4 box around the person in seg (which is w x h), with a margin. Tops are framed head to
    hips, like the half-body photos the model learned tops from, so the garment gets more pixels."""
    ys, xs = np.nonzero(seg > 0)
    if len(xs) == 0:
        return 0, 0, w, h
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    if slot == "upper":
        uy = np.nonzero(np.isin(seg, [L["upper"], L["dress"], L["larm"], L["rarm"]]))[0]
        if len(uy):
            y1 = min(y1, uy.max() + 0.12 * (y1 - y0))
            # keep the body's width, not the outstretched shadow
            sel = (ys <= y1)
            x0, x1 = xs[sel].min(), xs[sel].max()
    bw, bh = x1 - x0, y1 - y0
    m = 0.07 * max(bw, bh)
    x0, x1, y0, y1 = x0 - m, x1 + m, y0 - m, y1 + m
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bw, bh = x1 - x0, y1 - y0
    if bw / bh < 3 / 4:
        bw = bh * 3 / 4
    else:
        bh = bw * 4 / 3
    return int(cx - bw / 2), int(cy - bh / 2), int(cx + bw / 2), int(cy + bh / 2)


def crop_padded(img: np.ndarray, box):
    x0, y0, x1, y1 = box
    h, w = img.shape[:2]
    pl, pt, pr, pb = max(0, -x0), max(0, -y0), max(0, x1 - w), max(0, y1 - h)
    if any((pl, pt, pr, pb)):
        img = cv2.copyMakeBorder(img, pt, pb, pl, pr, cv2.BORDER_REPLICATE)
    return img[y0 + pt:y1 + pt, x0 + pl:x1 + pl]


class TryOn:
    def __init__(self, models_dir, device="cuda"):
        M = models_dir
        self.auto = AutoMasker(f"{M}/catvton", "cpu")
        self.vton = CatVTON(f"{M}/sd-inpaint", f"{M}/sd-vae-ft-mse",
                            f"{M}/catvton/mix-48k-1024/attention/model.safetensors", device)

    def check_person(self, img: Image.Image):
        """Quick quality report for a body photo."""
        img = ImageOps.exif_transpose(img).convert("RGB")
        small = img.copy(); small.thumbnail((768, 1024))
        seg = self.parse(small)
        frac = lambda *names: float(np.isin(seg, [L[n] for n in names]).mean())
        tips = []
        if frac("face") < 0.002:
            tips.append("No face found: face the camera.")
        if (seg > 0).mean() < 0.08:
            tips.append("You look small in the photo: stand closer or crop it.")
        if frac("lshoe", "rshoe", "lleg", "rleg", "pants", "skirt") < 0.01:
            tips.append("Your legs aren't in shot: a full-length photo lets bottoms be tried on.")
        if frac("larm", "rarm") < 0.005:
            tips.append("Arms not visible: keep them a little away from your sides.")
        return {"ok": not tips[:2], "tips": tips}

    def parse(self, img):
        """ATR human parsing (SCHP), used for framing and photo checks."""
        return np.asarray(self.auto.schp_atr(img.convert("RGB")), dtype=np.uint8)

    def apply(self, person: Image.Image, garment: Image.Image, slot: str, steps=50, seed=42, progress=None):
        person = ImageOps.exif_transpose(person).convert("RGB")
        P = np.asarray(person)
        H, W = P.shape[:2]
        # frame like CatVTON's own app: the whole photo, centre-cropped to 3:4 (a phone photo already is)
        if W / H > 3 / 4:
            cw = round(H * 3 / 4); box = ((W - cw) // 2, 0, (W - cw) // 2 + cw, H)
        else:
            ch = round(W * 4 / 3); box = (0, (H - ch) // 2, W, (H - ch) // 2 + ch)
        crop = crop_padded(P, box)
        crop_img = Image.fromarray(crop).resize(SIZE, Image.LANCZOS)
        mask, _ = self.auto(crop_img, PART[slot])
        mask = mask.filter(ImageFilter.GaussianBlur(9))  # as CatVTON's own app does (blur_factor=9)
        out = self.vton(crop_img, garment, mask, steps=steps, seed=seed, progress=progress)
        # use the model's output as it is, like CatVTON's own app: blending it back into the photo
        # through the soft mask let the old clothes show through at the edges (ghost arms, smeared hems)
        cw, ch = crop.shape[1], crop.shape[0]
        return out.resize((cw, ch), Image.LANCZOS) if (cw, ch) != SIZE else out
