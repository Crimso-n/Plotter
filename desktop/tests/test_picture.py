import io
import time

import numpy as np
import pytest
from conftest import fixture, pixels
from PIL import Image

from drawing_robot.core.picture import Picture, PictureError, levels, open_picture, samples

B = fixture("basics")


@pytest.mark.parametrize("i", range(9))
def test_levels_equal_the_page(i):
    q = B["levels"][i]
    raw, want = pixels([48, 34, q["raw"]]), pixels([48, 34, q["out"]])
    assert np.array_equal(levels(raw, q["con"]), want)


def test_levels_off():
    raw = pixels([48, 34, B["levels"][0]["raw"]])
    assert np.array_equal(levels(raw, 0), raw)


def save(tmp_path, name, im, **kw):
    f = tmp_path / name
    im.save(f, **kw)
    return f


def corner(p, n=20):
    """Average colour of the top left corner."""
    return p.sampler(420, 297, fit=False, contrast=0)(42, 30)[:4, :4].reshape(-1, 3).mean(axis=0)


def test_a_phone_photo_opens_upright(tmp_path):
    im = Image.new("RGB", (400, 200), "white")
    im.paste("red", (0, 0, 60, 60))                     # as stored: red in the top left; turned 90 degrees when shown
    ex = Image.Exif()
    ex[0x0112] = 6
    p = open_picture(save(tmp_path, "slika š č ž.jpg", im, exif=ex, quality=95))
    assert p.image.size == (200, 400) and p.name == "slika š č ž.jpg"
    top_right = np.asarray(p.image)[:30, -30:].reshape(-1, 3).mean(axis=0)
    assert top_right[0] > 200 and top_right[1] < 60


def test_see_through_becomes_white(tmp_path):
    im = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
    assert corner(open_picture(save(tmp_path, "a.png", im))).min() > 250
    pal = Image.new("P", (300, 200), 0)
    pal.putpalette([0, 0, 0] * 256)
    assert corner(open_picture(save(tmp_path, "b.png", pal, transparency=0))).min() > 250


@pytest.mark.parametrize("name,mode,color", [("a.jpg", "CMYK", (0, 0, 0, 0)), ("b.png", "L", 255), ("c.gif", "P", 0), ("d.bmp", "RGB", (255, 255, 255)),
                                             ("e.png", "1", 1), ("f.png", "I;16", 65535), ("g.tif", "F", 255.0), ("h.webp", "RGB", (255, 255, 255)), ("i.png", "LA", (255, 255))])
def test_all_kinds_of_pictures(tmp_path, name, mode, color):
    im = Image.new(mode, (300, 200), color)
    if mode == "P":
        im.putpalette([255] * 768)
    p = open_picture(save(tmp_path, name, im))
    assert p.image.mode == "RGB" and corner(p).min() > 240


def test_a_huge_photo_is_made_smaller_quickly(tmp_path):
    f = save(tmp_path, "big.jpg", Image.new("RGB", (8000, 6000), "gray"))
    t = time.perf_counter()
    p = open_picture(f)
    assert max(p.image.size) <= 3200 and time.perf_counter() - t < 3


@pytest.mark.parametrize("data", [b"hello, not a picture", b"", b"\x89PNG\r\n\x1a\n broken"])
def test_not_a_picture(tmp_path, data):
    f = tmp_path / "notes.txt"
    f.write_bytes(data)
    with pytest.raises(PictureError) as e:
        open_picture(f)
    assert "notes.txt" in str(e.value) and "Traceback" not in str(e.value)


def test_missing_file(tmp_path):
    with pytest.raises(PictureError):
        open_picture(tmp_path / "gone.png")


def test_cut_off_file(tmp_path):
    b = io.BytesIO()
    Image.effect_noise((600, 400), 80).save(b, "JPEG")
    f = tmp_path / "cut.jpg"
    f.write_bytes(b.getvalue()[:len(b.getvalue()) // 2])
    try:
        assert open_picture(f).image.size == (600, 400)   # what is there may be shown, or a plain message
    except PictureError as e:
        assert "cut.jpg" in str(e)


def test_fill_crops_and_fit_keeps_all():
    im = Image.new("RGB", (400, 100), "white")
    im.paste("red", (0, 0, 100, 100))
    p = Picture("t", im)
    fill, fit = (p.sampler(420, 297, fit=f, contrast=0)(42, 30) for f in (False, True))
    assert (fill[..., 1] > 200).all()                      # the red end is cut away
    red = fit[..., 1] < 100
    assert red.any() and red.any(axis=1).sum() <= 12 and (fit[0] == 255).all()


def test_samples_are_there():
    s = samples()
    assert [p.name for p in s] == ["Sunset", "Sphere", "Bloom", "Poster", "Sketch", "Notes", "Wheel", "Moon"]
    assert [p.style for p in s[3:]] == ["contour", "line", "notes", "pixel", "circles"]
    assert all(p.image.mode == "RGB" for p in s)


def test_scaling_is_close_to_the_page():
    """The page's own scaling cannot be copied exactly; the average difference must stay small."""
    p = samples()[3]
    nx, ny, data = fixture("poster")["cells"]
    d = np.abs(p.sampler(420, 297, fit=False, contrast=1)(nx, ny).astype(int) - pixels([nx, ny, data]))
    assert d.mean() < 1.5 and (d.max(axis=2) > 40).mean() < .02
