"""Letters for live text, drawn once as small pictures so the display can place them like type.

Needs Pillow and a font file; Helvetica Neue on a Mac by default. Only pictures of the letters and their widths end up in the files.
"""
FILE = "/System/Library/Fonts/HelveticaNeue.ttc"
REGULAR, BOLD, MEDIUM = 0, 1, 10                       # which face in that file
ALL = "".join(map(chr, range(0x21, 0x7F))) + "\u2026\u00b0\u00b1\u00b5\u03a9\u00d7\u2013"
FACES = {24: (23, REGULAR), 36: (36, MEDIUM), 64: (66, MEDIUM), 132: (134, BOLD)}      # field size: letter size and weight
BIG = {64: "0123456789:/-minh", 132: "0123456789"}      # large figures need only these
CHARS = {size: BIG.get(size, ALL) for size in FACES}
WEIGHT = {REGULAR: 400, MEDIUM: 500, BOLD: 700}


def cell_height(size):
    return size + 6


def baseline(size):
    return round(size * .9)


def face(size, scale=1):
    from PIL import ImageFont
    if __import__("sys").platform == "win32":
        return ImageFont.truetype("arialbd.ttf" if FACES[size][1] == BOLD else "arial.ttf", FACES[size][0] * scale)
    return ImageFont.truetype(FILE, FACES[size][0] * scale, index=FACES[size][1])


def measures():
    """Which letters each size has, and how far each one moves the next, in whole pixels."""
    faces = {size: face(size) for size in FACES}
    return {"chars": {str(s): CHARS[s] for s in FACES},
            "widths": {str(s): {c: max(1, round(faces[s].getlength(c))) for c in " " + CHARS[s]} for s in FACES}}


def letter(char, size, colour, background="#000000"):
    """One letter as a JPEG, on the page colour, exactly as wide as it moves the next one."""
    from PIL import Image, ImageDraw
    f = face(size)
    if f.getmask(char).getbbox() is None:
        raise ValueError("the font has no %r" % char)
    w, h = max(1, round(f.getlength(char))), cell_height(size)
    # drawn large and shrunk, because drawing small snaps thin strokes to whole pixels and makes them look heavy
    image = Image.new("RGB", (w * 8, h * 8), background)
    ImageDraw.Draw(image).text((0, baseline(size) * 8), char, font=face(size, 8), fill=colour, anchor="ls")
    image = image.resize((w, h), Image.BOX)
    import cv2
    import numpy
    pixels = numpy.array(image)[:, :, ::-1]
    data = cv2.imencode(".jpg", pixels, [cv2.IMWRITE_JPEG_QUALITY, 95, cv2.IMWRITE_JPEG_OPTIMIZE, 0, cv2.IMWRITE_JPEG_PROGRESSIVE, 0])[1].tobytes()
    return data, w, h
