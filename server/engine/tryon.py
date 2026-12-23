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


def frame(w, h, seg=None):
    """The 3:4 box of a w x h photo to work on. seg: the photo's human parsing, at any size.

    The model wants 3:4. A photo close to that is used whole, like CatVTON's own app does. From a wider
    one, the box follows the person instead of the middle. A taller one (what a phone camera filling
    the screen gives) loses floor and ceiling but never the person's head or feet: if they fill the
    height, the box is wider than the photo and crop_padded fills in the sides."""
    x0, x1, y0, y1 = 0.0, w, 0.0, h
    if seg is not None:
        ys, xs = np.nonzero(seg)
        if len(xs):
            sy, sx = h / seg.shape[0], w / seg.shape[1]
            # sideways, ignore the outer few percent: a speck of something else must not drag the box away
            left, right = np.percentile(xs, (3, 97))
            x0, x1, y0, y1 = left * sx, (right + 1) * sx, ys.min() * sy, (ys.max() + 1) * sy
    if w / h > 3 / 4:
        bw, bh = round(h * 3 / 4), h
        left = min(max(round((x0 + x1 - bw) / 2), 0), w - bw)
        return left, 0, left + bw, h
    bh = min(h, max(round(w * 4 / 3), round((y1 - y0) * 1.08)))
    bw = max(w, round(bh * 3 / 4))
    left, top = (w - bw) // 2, min(max(round((y0 + y1 - bh) / 2), 0), h - bh)
    return left, top, left + bw, top + bh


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
        seg = None
        if abs(W / H - 3 / 4) > 0.01:
            small = person.copy(); small.thumbnail((768, 1024))
            seg = self.parse(small)
        box = frame(W, H, seg)
        crop = crop_padded(P, box)
        crop_img = Image.fromarray(crop).resize(SIZE, Image.LANCZOS)
        mask, _ = self.auto(crop_img, PART[slot])
        mask = mask.filter(ImageFilter.GaussianBlur(9))  # as CatVTON's own app does (blur_factor=9)
        out = self.vton(crop_img, garment, mask, steps=steps, seed=seed, progress=progress)
        # use the model's output as it is, like CatVTON's own app: blending it back into the photo
        # through the soft mask let the old clothes show through at the edges (ghost arms, smeared hems)
        cw, ch = crop.shape[1], crop.shape[0]
        if (cw, ch) != SIZE:
            out = out.resize((cw, ch), Image.LANCZOS)
        left = max(0, -box[0])
        return out.crop((left, 0, left + min(cw, W), ch))  # without the filled-in sides
