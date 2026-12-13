from __future__ import annotations

import io
import zipfile

from PIL import Image

from fanpoint.seals import circular_mask_png
from fanpoint.uploads import extract_images_from_attachment


def _png_bytes(color=(255, 0, 0, 255), size=(64, 48)) -> bytes:
    img = Image.new("RGBA", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_extract_single_png() -> None:
    raw = _png_bytes()
    images, skipped = extract_images_from_attachment(
        raw, filename="a.png", content_type="image/png", max_files=10
    )
    assert skipped == 0
    assert len(images) == 1
    assert images[0][0] == "a.png"


def test_extract_zip_multiple() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("one.png", _png_bytes((0, 255, 0, 255)))
        zf.writestr("two.png", _png_bytes((0, 0, 255, 255)))
        zf.writestr("readme.txt", b"nope")
    images, skipped = extract_images_from_attachment(
        buf.getvalue(), filename="pack.zip", max_files=10
    )
    assert len(images) == 2
    assert skipped == 1


def test_circular_mask_is_square_png() -> None:
    raw = _png_bytes(size=(120, 80))
    out = circular_mask_png(raw, size=64)
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (64, 64)
        assert im.mode == "RGBA"
        # 角は透明（円の外）
        assert im.getpixel((0, 0))[3] == 0
        # 中央は本画像（赤寄り）
        center = im.getpixel((32, 32))
        assert center[3] > 0
        assert center[0] > 200
        # 円周付近はシール風の白縁（縁が細いので外周寄りを見る）
        rim = im.getpixel((32, 2))
        assert rim[3] > 200
        assert rim[0] > 230 and rim[1] > 230 and rim[2] > 220
