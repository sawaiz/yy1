"""Letters for live text, drawn once as small pictures so the display can place them like type.

Needs Pillow and a font file; Helvetica Neue on a Mac by default. Only pictures of the letters and their widths end up in the files.
"""
import json
import pathlib
import sys

FONT = "/System/Library/Fonts/HelveticaNeue.ttc"
WIDTHS = pathlib.Path(__file__).parents[2] / "yy1" / "font.json"
CHARS = "".join(map(chr, range(0x21, 0x7F))) + "\u2026\u00b0\u00b1\u00b5\u03a9\u00d7\u2013"
POINT = {20: 20, 24: 23, 32: 31}      # letter size for each field size


def cell_height(size):
    return size + 6


def face(size, scale=1):
    from PIL import ImageFont
    return ImageFont.truetype(FONT, POINT[size] * scale)


def widths():
    """How far each letter moves the next one, in whole pixels."""
    out = {}
    for size in POINT:
        f = face(size)
        out[str(size)] = {c: max(1, round(f.getlength(c))) for c in " " + CHARS}
    return out


def letter(char, size, colour, background="#ffffff"):
    """One letter as a JPEG, on the card colour, exactly as wide as it moves the next one."""
    from PIL import Image, ImageDraw
    f = face(size)
    if f.getmask(char).getbbox() is None:
        raise ValueError("the font has no %r" % char)
    w, h = max(1, round(f.getlength(char))), cell_height(size)
    # drawn large and shrunk, because drawing small snaps thin strokes to whole pixels and makes them look heavy
    image = Image.new("RGB", (w * 8, h * 8), background)
    ImageDraw.Draw(image).text((0, round(size * .9) * 8), char, font=face(size, 8), fill=colour, anchor="ls")
    image = image.resize((w, h), Image.BOX)
    import cv2
    import numpy
    pixels = numpy.array(image)[:, :, ::-1]
    data = cv2.imencode(".jpg", pixels, [cv2.IMWRITE_JPEG_QUALITY, 95, cv2.IMWRITE_JPEG_OPTIMIZE, 0, cv2.IMWRITE_JPEG_PROGRESSIVE, 0])[1].tobytes()
    return data, w, h


if __name__ == "__main__":
    WIDTHS.write_text(json.dumps({"chars": CHARS, "widths": widths()}, ensure_ascii=True, indent=0) + "\n")
    sys.stdout.write("wrote %s\n" % WIDTHS)
