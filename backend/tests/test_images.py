import io

import pytest
from PIL import Image

from app import images, service
from tests import samples


def _proc(data):
    return images.process_upload([data])


@pytest.mark.parametrize("maker", [samples.png_bytes, samples.jpeg_bytes, samples.webp_bytes])
def test_img01_valid_formats(maker):
    out = _proc(maker())
    img = Image.open(io.BytesIO(out.png_bytes))
    assert img.format == "PNG" and (out.width, out.height) == (64, 48)


def test_img01_downscale_longest_side():
    out = _proc(samples.png_bytes(3000, 1000))
    assert max(out.width, out.height) == 1568 and out.width == 1568 and out.height == 523


@pytest.mark.parametrize("data,status", [
    (samples.corrupt_png(), 422),       # IMG-02
    (b"just some text, not an image", 415),   # IMG-03
    (samples.pdf_bytes(), 415),         # IMG-09
    (samples.truncated_png(), 422),     # IMG-10
])
def test_bad_uploads(data, status):
    # Spec: SEC-03
    with pytest.raises(images.ImageError) as e:
        _proc(data)
    assert e.value.status == status


def test_img04_oversize_stops_reading(monkeypatch):
    # Spec: A-04 (413 at the service layer; HTTP mapping in test_main_http)
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    read = {"n": 0}

    def body():
        for _ in range(100):
            read["n"] += 1
            if read["n"] > 3:          # limit (1 chunk) + 1 chunk + 1 for slack
                raise AssertionError("read past the limit")
            yield b"x" * (1024 * 1024)
    with pytest.raises(images.ImageError) as e:
        images.process_upload(body())
    assert e.value.status == 413 and read["n"] == 2


def test_img04_content_length_rejected_without_reading(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")

    def body():
        raise AssertionError("body must not be read")
        yield b""
    with pytest.raises(images.ImageError) as e:
        images.process_upload(body(), content_length=5 * 1024 * 1024)
    assert e.value.status == 413


def test_img05_exif_stripped_and_img08_rotated():
    out = _proc(samples.jpeg_with_exif_rotation(40, 20))
    img = Image.open(io.BytesIO(out.png_bytes))
    assert (out.width, out.height) == (20, 40)          # rotated upright
    assert len(img.getexif()) == 0 and "exif" not in img.info


def test_img07_decompression_bomb_header():
    # Spec: SEC-03
    with pytest.raises(images.ImageError) as e:
        _proc(samples.huge_dims_png())
    assert e.value.status == 413


def test_img07_pixel_cap_from_env(monkeypatch):
    monkeypatch.setenv("MAX_IMAGE_PIXELS", "1000")
    with pytest.raises(images.ImageError) as e:
        _proc(samples.png_bytes(40, 40))   # 1600 px > cap (warning range) -> rejected
    assert e.value.status == 413


def test_img06_filename_never_used():
    # The service API takes only byte chunks: there is no filename parameter at all.
    import inspect
    assert "filename" not in inspect.signature(service.battle_scout).parameters
    assert "filename" not in inspect.signature(images.process_upload).parameters
