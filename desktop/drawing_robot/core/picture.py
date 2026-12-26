"""Opening pictures and reading them on a grid of cells."""
import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .pens import brightness

ASSETS = Path(__file__).parent.parent / "assets"
LONGEST = 3200                          # longer sides are scaled down to this
Image.MAX_IMAGE_PIXELS = None           # the size is checked here instead, with a message of our own
TOO_BIG = 400_000_000


class PictureError(Exception):
    """Says in plain words why a file cannot be used."""


@dataclass(eq=False)
class Picture:
    name: str
    image: Image.Image                  # RGB
    style: str = ""                     # the style it shows off best (sample pictures only)
    _whole = None                       # the picture with white around it, kept for the next time

    def on_paper(self, w, h, fit):
        """The part of the picture that goes on w by h paper, as (image, box): cropped to fill it, or whole with white around it."""
        im, (sw, sh) = self.image, self.image.size
        wide = sw / sh > w / h
        if fit:
            size = (sw, max(sh, round(sw * h / w))) if wide else (max(sw, round(sh * w / h)), sh)
            if not self._whole or self._whole.size != size:
                self._whole = Image.new("RGB", size, "white")
                self._whole.paste(im, ((size[0] - sw) // 2, (size[1] - sh) // 2))
            return self._whole, (0, 0, *size)
        cw, ch = (sh * w / h, sh) if wide else (sw, sw * h / w)
        return im, ((sw - cw) / 2, (sh - ch) / 2, (sw + cw) / 2, (sh + ch) / 2)

    def sampler(self, w, h, fit=False, contrast=1.0):
        """A function (nx, ny) -> colours (ny, nx, 3) of the picture on w by h paper, divided into nx by ny cells."""
        def sample(nx, ny):
            im, box = self.on_paper(w, h, fit)
            return levels(read(im, box, nx, ny), contrast)
        return sample

    def part(self, x, y, w, h, nx, ny):
        """Any part of the picture, given in picture pixels, on a grid of nx by ny."""
        return read(self.image, (max(0, x), max(0, y), min(self.image.width, x + w), min(self.image.height, y + h)), nx, ny)


def read(im, box, nx, ny):
    shrink = (box[2] - box[0]) >= nx
    return np.asarray(im.resize((nx, ny), Image.Resampling.HAMMING if shrink else Image.Resampling.BICUBIC, box=box))


def levels(rgb, contrast):
    """Stretch the tones so the darkest parts become black and the paper white; contrast 0 leaves the picture alone."""
    if contrast <= 0:
        return rgb
    n = rgb.shape[0] * rgb.shape[1]
    seen = np.cumsum(np.bincount(np.floor(brightness(rgb) * 255 + .5).astype(np.uint8).ravel(), minlength=256))
    lo = int((seen < n * .01).sum())
    upto = np.flatnonzero(seen <= n * .99)
    hi = int(upto[-1]) if len(upto) else 255
    mid = int((seen < n * .5).sum())
    lo = min(lo * contrast, 30 * min(contrast, 1))
    hi = max(255 - (255 - hi) * contrast, lo + 24)
    k, bend = 255 / (hi - lo), 1.0
    mt = min(1.0, max(0.0, (mid - lo) * k / 255))
    if mt < .38:                        # a dark picture is brightened so its middle tones stay apart
        bend = 1 + (np.log(.38) / np.log(max(mt, .03)) - 1) * min(1, contrast)
    t = np.clip((np.arange(256) - lo) * k / 255, 0, 1)
    return np.floor(255 * t ** bend + .5).astype(np.uint8)[rgb]


def open_picture(path):
    path = Path(path)
    name = path.name
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise PictureError(f"Can't find {name}. It may have been moved or deleted.") from None
    except OSError:
        raise PictureError(f"Can't read {name}. Check that no other program has it open and that you may open it.") from None
    try:
        im = Image.open(io.BytesIO(data))
        if im.width * im.height > TOO_BIG:
            raise PictureError(f"{name} is too big ({im.width} × {im.height} pixels). Save it smaller and open it again.")
        im.draft("RGB", (LONGEST, LONGEST))   # large photos: decode at a fraction of the size
        im = to_rgb(ImageOps.exif_transpose(im))
    except UnidentifiedImageError:
        more = " Photos from an iPhone (HEIC) have to be saved as JPG first." if path.suffix.lower() in (".heic", ".heif") else ""
        raise PictureError(f"{name} isn't a picture this program can open. Use JPG, PNG, WebP, GIF, BMP or TIFF.{more}") from None
    except MemoryError:
        raise PictureError(f"{name} is too big for this computer's memory. Save it smaller and open it again.") from None
    except (OSError, SyntaxError, ValueError, EOFError, IndexError):
        raise PictureError(f"{name} is damaged and can't be opened. Try saving it again from where it came from.") from None
    if min(im.size) < 2:
        raise PictureError(f"{name} is only {im.width} × {im.height} pixels. Use a larger picture.")
    if max(im.size) > LONGEST:
        im.thumbnail((LONGEST, LONGEST), Image.Resampling.HAMMING)
    return Picture(name, im)


def to_rgb(im):
    """Any kind of picture as plain colours on white paper."""
    if im.mode.startswith("I") or im.mode == "F":          # 16-bit greys and measured values
        v = np.nan_to_num(np.asarray(im, dtype=float))
        top = v.max()
        v = v * (255 if top <= 1 else 1 if top <= 255 else 255 / max(65535, top))
        return Image.fromarray(np.clip(v, 0, 255).astype(np.uint8)).convert("RGB")
    icc = im.info.get("icc_profile")
    if im.has_transparency_data:
        im = im.convert("RGBA")
        out = Image.new("RGB", im.size, "white")
        out.paste(im, mask=im.getchannel("A"))
        im = out
    if icc and im.mode in ("RGB", "CMYK"):                  # colours of a wide-gamut phone photo, as a browser shows them
        try:
            from PIL import ImageCms
            srgb = ImageCms.createProfile("sRGB")
            return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), srgb, outputMode="RGB")
        except Exception:                                   # a broken profile is no reason to refuse the picture
            pass
    return im.convert("RGB")


SAMPLES = (("Sunset", ""), ("Sphere", ""), ("Bloom", ""), ("Poster", "contour"), ("Sketch", "line"), ("Notes", "notes"),
           ("Wheel", "pixel"), ("Moon", "circles"))


@lru_cache(maxsize=1)
def samples():
    return [Picture(n, Image.open(ASSETS / "samples" / f"{n.lower()}.png").convert("RGB"), s) for n, s in SAMPLES]
