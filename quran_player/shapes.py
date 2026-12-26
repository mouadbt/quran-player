"""Pictures behind the text: round boxes, the star, the wave and covers.

All but the cover return (width, height, alpha) with one byte of alpha per
pixel; the terminal adds the colour.
"""

import math
import subprocess
from functools import lru_cache

WAVE = 40  # pixels from one crest to the next


def _byte(cover):
    return 0 if cover <= 0 else 255 if cover >= 1 else round(cover * 255)


def _edge(radius, row):
    """Alpha of the first pixels of a row that starts at a round corner."""
    if row >= radius:
        return b"\xff" * radius
    y = radius - row - 0.5
    return bytes(_byte(radius - math.hypot(radius - i - 0.5, y) + 0.5) for i in range(radius))


def _box_rows(width, height, left, right):
    top = [
        _edge(left, row) + b"\xff" * (width - left - right) + _edge(right, row)[::-1]
        for row in range(max(left, right))
    ]
    return top + [b"\xff" * width] * (height - 2 * len(top)) + top[::-1]


def box(width, height, left, right):
    """A box with round corners: one radius for the left ones, one for the right ones."""
    return width, height, b"".join(_box_rows(width, height, left, right))


def foot(width, height):
    """The round lower end of a bar."""
    return width, height, b"".join(_box_rows(width, 2 * height, height, height)[height:])


@lru_cache(maxsize=1)
def _outline(steps=720):
    """Radius of the eight-point star along one eighth of a turn: two soft squares, one turned."""
    out = []
    for i in range(steps + 1):
        angle = i / steps * math.pi / 4
        squares = [
            (abs(math.cos(a)) ** 12 + abs(math.sin(a)) ** 12) ** (-1 / 12) for a in (angle, angle + math.pi / 4)
        ]
        out.append(sum(r**40 for r in squares) ** (1 / 40))
    top = max(out)
    return [r / top for r in out]


def _star_rows(size):
    full = size / 2
    outline = _outline()
    steps = (len(outline) - 1) / (math.pi / 4)
    rows = []
    for j in range(size // 2):  # one quarter, the rest is mirrored
        y = full - j - 0.5
        row = bytearray(size // 2)
        for i in range(size // 2):
            x = full - i - 0.5
            far = math.hypot(x, y)
            if far < full * 0.7:
                row[i:] = b"\xff" * (len(row) - i)
                break
            if far < full + 0.5:
                row[i] = _byte(full * outline[int(math.atan2(y, x) % (math.pi / 4) * steps)] - far + 0.5)
        rows.append(bytes(row + row[::-1]))
    return rows + rows[::-1]


def star(width, height, radius):
    """The star in the upper right part of a poster, as far from its edges as the corners are round."""
    size = int(min(width * 0.8, height * 0.8, width - 2 * radius, height - 2 * radius)) // 2 * 2
    left, right = bytes(width - size - radius), bytes(radius)
    rows = [left + row + right for row in _star_rows(size)]
    empty = [bytes(width)]
    return width, height, b"".join(empty * radius + rows + empty * (height - size - radius))


def shade(width, height, radius):
    """Darker and darker towards the lower edge of a round box."""
    out = []
    for j, row in enumerate(_box_rows(width, height, radius, radius)):
        depth = min(1, max(0, (j / height - 0.25) / 0.6)) * 0.88
        out.append(row.translate(bytes(round(a * depth) for a in range(256))))
    return width, height, b"".join(out)


def wave(width, height, swing, thick):
    """A line across the whole width, straight when swing is 0."""
    rows = []
    for j in range(height):
        period = bytearray()
        for i in range(WAVE):
            turn = (i + 0.5) / WAVE * 2 * math.pi
            away = abs(j + 0.5 - height / 2 - swing * math.sin(turn))
            slope = swing * 2 * math.pi / WAVE * math.cos(turn)
            period.append(_byte(thick / 2 - away / math.hypot(1, slope) + 0.5))
        rows.append((bytes(period) * (width // WAVE + 1))[:width])
    return width, height, b"".join(rows)


def cover(width, height, radius, art):
    """The picture of a file, cut to fill a round box, in full colour."""
    fit = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    try:
        pixels = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "-", "-vf", fit, "-pix_fmt", "rgba", "-f", "rawvideo", "-"],
            input=art.png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        pixels = b""
    if len(pixels) != width * height * 4:
        return width, height, bytes(width * height * 4)
    pixels = bytearray(pixels)
    pixels[3::4] = box(width, height, radius, radius)[2]
    return width, height, bytes(pixels)
