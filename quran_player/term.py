"""Terminal basics: colours from the user's theme, a drawing canvas, pictures, keys and mouse."""

import base64
import fcntl
import itertools
import os
import re
import select
import signal
import struct
import sys
import termios
import tty
import unicodedata
import zlib

from . import shapes

# ---------------------------------------------------------------- text width


def char_width(ch):
    if unicodedata.category(ch) in ("Mn", "Me", "Cf", "Cc", "Cs"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def text_width(text):
    return sum(map(char_width, text))


def clip(text, width):
    """Cut to a width, ending in … when something was lost."""
    if width <= 0:
        return ""
    if text_width(text) <= width:
        return text
    out, used = "", 1
    for ch in text:
        used += char_width(ch)
        if used > width:
            break
        out += ch
    return out + "…"


# -------------------------------------------------------------------- colours


def mix(a, b, amount):
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


class Theme:
    """Turns style names into escape codes.

    A style is any mix of a surface (see SURFACES), a text colour ("accent",
    "muted", "dim", "on-solid") and "bold". The shades are mixed from four
    colours the terminal reports: text, background, blue and magenta, which hold
    the two accents of most palettes. Until it answers (or if it never does) plain ANSI
    colours are used.
    """

    QUERY = "\033]10;?\033\\\033]11;?\033\\\033]4;4;?\033\\\033]4;5;?\033\\"
    SURFACES = ("card", "high", "main", "deep", "third", "solid")

    def __init__(self):
        self.colors = {}
        self._build()

    @property
    def known(self):
        return len(self.colors) == 4

    def learn(self, name, rgb):
        """Returns True when the colour is new."""
        if self.colors.get(name) == rgb:
            return False
        self.colors[name] = rgb
        self._build()
        return True

    def _build(self):
        self.rgb = {}
        self.codes = {
            "bold": "1", "accent": "34", "second": "35", "muted": "90", "dim": "90", "on-solid": "30",
            "card": "", "high": "7", "main": "", "deep": "7", "third": "7", "solid": "34;7",
        }
        if not self.known:
            return
        fg, bg, accent, second = (self.colors[k] for k in ("fg", "bg", "accent", "second"))
        self.rgb = {
            "card": mix(bg, fg, 0.06),
            "high": mix(bg, mix(fg, accent, 0.4), 0.17),
            "main": mix(bg, accent, 0.27),
            "deep": mix(bg, accent, 0.42),
            "third": mix(bg, second, 0.34),
            "solid": accent,
            "accent": accent,
            "second": second,
            "on-solid": bg,
            "muted": mix(bg, fg, 0.7),
            "dim": mix(bg, fg, 0.46),
        }
        for name in ("accent", "second", "muted", "dim", "on-solid"):
            self.codes[name] = "38;2;%d;%d;%d" % self.rgb[name]
        for name in self.SURFACES:
            self.codes[name] = "48;2;%d;%d;%d" % self.rgb[name]
        self.codes["solid"] += ";" + self.codes["on-solid"]

    def sgr(self, style):
        codes = [self.codes[name] for name in style.split()]
        return "\033[" + ";".join(["0", *filter(None, codes)]) + "m"


# --------------------------------------------------------------------- canvas


class Big(str):
    """A cell under letters of double size or more. Only the first one has something to write."""


class Canvas:
    """A frame. With pictures, surfaces are exact to the pixel and lie behind the
    text; without them they are coloured characters."""

    PILL = 99.0  # a radius that is always too big

    def __init__(self, width, height, images=False, big=False):
        self.w, self.h = width, height
        self.images, self.big = images, big  # what the terminal can do
        self.rows = [[(" ", "")] * width for _ in range(height)]
        self.spots = []  # clickable areas
        self.large_rows = set()  # rows with letters that reach into the next one
        self.shapes = []  # pictures behind the text, from back to front, see Terminal._parts

    def _style(self, style):
        """With pictures the surface is not part of the text, only the colour that is read on it."""
        if not self.images:
            return style
        names = ("on-solid" if name == "solid" else name for name in style.split())
        return " ".join(name for name in names if name not in Theme.SURFACES)

    def put(self, x, y, text, style="", width=None, click=None):
        """Write text, cut to width. Returns the column after it."""
        limit = self.w if width is None else min(self.w, x + width)
        if not 0 <= y < self.h or x < 0:
            return x
        start, row, style = x, self.rows[y], self._style(style)
        for ch in clip(text, limit - x):
            size = char_width(ch)
            if size == 0:
                if x > start and unicodedata.category(ch) == "Mn":
                    row[x - 1] = (row[x - 1][0] + ch, row[x - 1][1])
                continue
            row[x] = (ch, style)
            if size == 2:
                row[x + 1] = ("", style)
            x += size
        if click:
            self.click(start, y, x - start, 1, click)
        return x

    def fill(self, x, y, w, h, style):
        for row in self.rows[max(0, y) : y + h]:
            for i in range(max(0, x), min(self.w, x + w)):
                row[i] = (" ", style)

    def surface(self, x, y, w, h, name, radius=1.3, gap=0.2, part=1.0):
        """An area with round corners. The radius is in rows, or one for each side: (left, right).

        The gap, also in rows, keeps it away from its neighbours. Without one it is as
        wide as its characters, and a negative one makes it higher than them. Part is
        how much of the width is painted."""
        if self.images:
            left, right = radius if isinstance(radius, tuple) else (radius, radius)
            self.shapes.append(("box", x, y, w, h, name, left, right, gap, part))
        else:
            self.fill(x, y, round((w - (gap > 0)) * part), h, name)

    def large(self, x, y, text, style, scale):
        """Text `scale` rows high and as many times wider."""
        self._large(x, y, text, style, scale, scale * text_width(text), f"s={scale}")

    def large_icon(self, x, y, icon, style):
        """An icon of double size in the middle of 6 columns and 3 rows."""
        self._large(x, y, icon.strip(), style, 3, 6, "s=3:w=2:n=2:d=3:v=2:h=2")

    def _large(self, x, y, text, style, scale, size, meta):
        for i in range(scale):
            first = f"\033]66;{meta};{text}\a" if i == 0 else f"\033[{size}C"
            self.large_rows.add(y + i)
            self.rows[y + i][x : x + size] = [(Big(first), self._style(style))] + [(Big(), self._style(style))] * (size - 1)

    def click(self, x, y, w, h, action):
        """action(column inside the area) runs when the area is clicked."""
        self.spots.append((x, y, w, h, action))

    def hit(self, x, y):
        for sx, sy, w, h, action in reversed(self.spots):
            if sx <= x < sx + w and sy <= y < sy + h:
                return lambda: action(x - sx)
        return None

    def text(self):
        return "\n".join("".join(" " if isinstance(ch, Big) else ch for ch, _ in row) for row in self.rows)


# ---------------------------------------------------------------------- input

KEYS = {
    b"\033[A": "up", b"\033[B": "down", b"\033[C": "right", b"\033[D": "left",
    b"\033OA": "up", b"\033OB": "down", b"\033OC": "right", b"\033OD": "left",
    b"\033[H": "home", b"\033[F": "end", b"\033OH": "home", b"\033OF": "end",
    b"\033[1~": "home", b"\033[4~": "end", b"\033[3~": "del", b"\033[5~": "pgup", b"\033[6~": "pgdn",
    b"\r": "enter", b"\n": "enter", b"\t": "tab", b"\x7f": "backspace", b"\x08": "backspace",
    b"\x15": "ctrl+u", b"\x17": "ctrl+w",
}
COLOR_NAMES = {b"10": "fg", b"11": "bg", b"4;4": "accent", b"4;5": "second"}

_MOUSE = re.compile(rb"\033\[<(\d+);(\d+);(\d+)([Mm])")
_COLOR = re.compile(rb"\033\](10|11|4;4|4;5);rgba?:([0-9a-fA-F]+)/([0-9a-fA-F]+)/([0-9a-fA-F]+)")
_CURSOR = re.compile(rb"\033\[\d+;(\d+)R")
_OSC = re.compile(rb"\033\][^\033\a]*(?:\033\\|\a)")
_IMAGE = re.compile(rb"\033_[^\033]*\033\\")
_ESCAPE = re.compile(rb"\033(?:\[[0-?]*[ -/]*[@-~]|O[A-Za-z])")


def parse(data):
    """Bytes -> (events, unfinished rest).

    Events are ("key", name), ("click", x, y), ("wheel", step), ("color", name, rgb)
    and ("images",) or ("big",) when the terminal can show pictures or big letters.
    """
    events = []
    while data:
        if data[:1] == b"\033":
            if len(data) == 1:
                break
            if data[:2] == b"\033]":
                match = _OSC.match(data)
                if not match:
                    break
                color = _COLOR.match(match[0])
                if color:
                    rgb = tuple(int(part, 16) * 255 // (16 ** len(part) - 1) for part in color.groups()[1:])
                    events.append(("color", COLOR_NAMES[color[1]], rgb))
            elif data[:2] == b"\033_":
                match = _IMAGE.match(data)
                if not match:
                    break
                if match[0].endswith(b";OK\033\\"):
                    events.append(("images",))
            elif data[:2] in (b"\033[", b"\033O"):
                match = _ESCAPE.match(data)
                if not match:
                    break
                mouse = _MOUSE.fullmatch(match[0])
                if mouse:
                    button, x, y = (int(mouse[i]) for i in (1, 2, 3))
                    if button in (64, 65):
                        events.append(("wheel", 1 if button == 65 else -1))
                    elif button == 0 and mouse[4] == b"M":
                        events.append(("click", x - 1, y - 1))
                elif cursor := _CURSOR.fullmatch(match[0]):
                    if cursor[1] == b"3":  # the test letter was two columns wide
                        events.append(("big",))
                elif match[0] in KEYS:
                    events.append(("key", KEYS[match[0]]))
            else:  # Esc followed by another key
                events.append(("key", "esc"))
                data = data[1:]
                continue
            data = data[match.end() :]
        elif data[:1] in KEYS:
            events.append(("key", KEYS[data[:1]]))
            data = data[1:]
        else:
            size = 1 if data[0] < 0xC0 else 2 if data[0] < 0xE0 else 3 if data[0] < 0xF0 else 4
            if len(data) < size:
                break
            char = data[:size].decode("utf-8", "ignore")
            if char and (char.isprintable() or unicodedata.category(char) == "Cf"):
                events.append(("key", char))
            data = data[size:]
    return events, data


class Terminal:
    ENTER = "\033[?1049h\033[?25l\033[?7l\033[?1000h\033[?1006h"
    LEAVE = "\033[?1006l\033[?1000l\033[?7h\033[?25h\033[0m\033[?1049l"

    # Writes one letter of double size and asks where the cursor is now.
    ASK_BIG = "\033[H\033]66;s=2; \a\033[6n\033[2J"

    # Pictures use the kitty graphics protocol, with numbers from this one on.
    IMAGE = 7114
    ASK_IMAGES = f"\033_Gi={IMAGE},s=1,v=1,a=q,t=d,f=24;AAAA\033\\"
    KEEP = 60  # pictures that may wait in the terminal for their next use

    def __init__(self):
        self.fd = sys.stdin.fileno()
        self.out = sys.stdout.fileno()
        self.theme = Theme()
        self.images = self.big = False  # known once the terminal has answered
        self.pixels = 0, 0  # size of a character
        self.shown = []
        self.shown_size = None
        self.shown_large = set()
        self.shown_codes = None
        self.sent = {}  # what is drawn -> number of its picture
        self.numbers = itertools.count(self.IMAGE + 1)
        self.placed = {}  # (number, copy) -> place on the screen

    def __enter__(self):
        self.saved = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        mode = termios.tcgetattr(self.fd)
        mode[0] &= ~(termios.IXON | termios.ICRNL)
        mode[6][termios.VSUSP] = b"\0"  # Ctrl+Z would leave a broken screen
        termios.tcsetattr(self.fd, termios.TCSANOW, mode)
        self.write(self.ENTER + self.ASK_IMAGES + self.ASK_BIG)
        return self

    def __exit__(self, *_):
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)  # nothing may interrupt the cleanup
        try:
            self.write((self._forget(self.sent) if self.images else "") + self.LEAVE)
            termios.tcsetattr(self.fd, termios.TCSAFLUSH, self.saved)
        except (OSError, termios.error):
            pass  # the window is already gone

    def write(self, text):
        data = text.encode("utf-8", "replace")
        while data:
            data = data[os.write(self.out, data) :]

    def ask_colors(self):
        self.write(Theme.QUERY)

    def size(self):
        size = os.get_terminal_size(self.out)
        return size.columns, size.lines

    def measure(self):
        """Finds the size of a character in pixels, 0 when the terminal does not tell."""
        lines, columns, width, height = struct.unpack("HHHH", fcntl.ioctl(self.out, termios.TIOCGWINSZ, bytes(8)))
        self.pixels = width // columns, height // lines

    def read(self):
        events, rest = [], b""
        while True:
            data = os.read(self.fd, 65536)
            if not data:
                raise SystemExit
            new, rest = parse(rest + data)
            events += new
            # An unfinished sequence gets a moment to complete; a lone Esc stays alone.
            if not rest or not select.select([self.fd], [], [], 0.03)[0]:
                break
        if rest == b"\033":
            events.append(("key", "esc"))
        return events

    def paint(self, canvas):
        """Write only the rows that changed, and the pictures when they did."""
        out = []
        size = canvas.w, canvas.h, self.pixels
        resized = size != self.shown_size
        if resized or self.shown_codes != self.theme.codes:
            self.shown, self.shown_size, self.shown_codes = [None] * canvas.h, size, self.theme.codes
            out.append(self._forget(self.sent) + "\033[0m\033[2J")
        changed = [row != before for row, before in zip(canvas.rows, self.shown)]
        # Letters that span rows can only be replaced as a whole: wipe all of their rows first.
        large = self.shown_large | canvas.large_rows
        for rows, step in ((range(canvas.h - 1), 1), (range(canvas.h - 1, 0, -1), -1)):
            for y in rows:
                changed[y + step] |= changed[y] and {y, y + step} <= large
        out += [f"\033[0m\033[{y + 1};1H\033[2K" for y in sorted(large) if y < canvas.h and changed[y]]
        self.shown_large = canvas.large_rows
        for y, row in enumerate(canvas.rows):
            if not changed[y]:
                continue
            out.append(f"\033[{y + 1};1H")
            style = None
            for ch, cell_style in row:
                if cell_style != style:
                    style = cell_style
                    out.append(self.theme.sgr(style))
                out.append(ch)
        out += self._place(canvas.shapes)
        if any(out):
            self.write("\033[?2026h" + "".join(out) + "\033[0m\033[?2026l")
        self.shown = canvas.rows

    def _send(self, number, kind, data):
        """Hands a picture to the terminal, in pieces of the size the protocol allows."""
        data = base64.standard_b64encode(data).decode()
        pieces = [data[i : i + 4096] for i in range(0, len(data), 4096)]
        out = []
        for i, piece in enumerate(pieces):
            head = f"a=t,{kind},t=d,i={number},q=2," if i == 0 else ""
            out.append(f"\033_G{head}m={int(i < len(pieces) - 1)};{piece}\033\\")
        return "".join(out)

    def _forget(self, keys):
        out = []
        for key in list(keys):
            number = self.sent.pop(key)
            self.placed = {spot: place for spot, place in self.placed.items() if spot[0] != number}
            out.append(f"\033_Ga=d,d=I,i={number},q=2\033\\")
        return "".join(out)

    def _place(self, wanted):
        """Puts the shapes of this frame on the screen and takes the others away."""
        out, placed, used = [], {}, set()
        cw, ch = self.pixels
        parts = [part for shape in wanted for part in self._parts(*shape)] if self.theme.known and cw and ch else []
        for layer, (key, x, y, width, height) in enumerate(parts):
            if width < 1 or height < 1:
                continue
            if key not in self.sent:
                self.sent[key] = next(self.numbers)
                out.append(self._draw(self.sent[key], *key))
            used.add(key)
            number, copy = self.sent[key], 1
            while (number, copy) in placed:
                copy += 1
            placed[number, copy] = max(0, x), max(0, y), width, height, layer - 1000
        for (number, copy), place in placed.items():
            if self.placed.get((number, copy)) != place:
                x, y, width, height, layer = place
                out.append(
                    f"\033[{y // ch + 1};{x // cw + 1}H\033_Ga=p,i={number},p={copy},X={x % cw},Y={y % ch},"
                    f"w={width},h={height},C=1,z={layer},q=2\033\\"
                )
        for number, copy in self.placed.keys() - placed.keys():
            out.append(f"\033_Ga=d,d=i,i={number},p={copy},q=2\033\\")
        self.placed = placed
        # Covers are big, everything else only piles up while the window changes.
        idle = [key for key in self.sent if key not in used]
        out.append(self._forget(idle if len(idle) > self.KEEP else [key for key in idle if key[1] == "cover"]))
        return out

    def _parts(self, kind, x, y, w, h, *details):
        """The pictures a shape is made of: (what to draw, x, y, visible width, visible height) in pixels."""
        cw, ch = self.pixels
        x, y, w, h = x * cw, y * ch, w * cw, h * ch
        if kind == "box":
            color, left, right, gap, part = details
            gap = round(ch * gap)
            y, h = y + gap, h - 2 * gap
            if gap > 0:
                x, w = x + gap, w - 2 * gap
            radii = tuple(int(min(radius * ch, h / 2, w / 2)) for radius in (left, right))
            return [((color, "box", w, h, *radii), x, y, round(w * part), h)]
        if kind == "wave":
            fraction, moving = details
            thick = max(2, round(ch / 6))
            space = thick + thick // 2
            at = round((w - thick) * min(1, max(0, fraction)))
            rest = at + thick + space
            return [
                (("accent", "box", thick, h, thick // 2, thick // 2), x + at, y, thick, h),
                (("accent", "wave", w, h, ch / 7 if moving else 0, thick), x, y, at - space, h),
                (("deep", "wave", w, h, 0, thick), x + rest, y, w - rest, h),
            ]
        if kind == "bars":
            (levels,) = details
            slot = w / len(levels)
            wide = max(2, int(slot * 0.62))
            end = wide // 2
            key = "accent", "box", wide, h, end, end
            foot = "accent", "foot", wide, end
            out = []
            for i, level in enumerate(levels):
                high = max(wide, round(h * min(1, level)))
                left = x + round(slot * i + (slot - wide) / 2)
                out += [(key, left, y + h - high, wide, high - end), (foot, left, y + h - end, wide, end)]
            return out
        # What fills the poster: the star, a cover and the shade that keeps text on it readable.
        gap = round(ch * 0.2)
        x, y, w, h = x + gap, y + gap, w - 2 * gap, h - 2 * gap
        return [((details[0], kind, w, h, round(1.3 * ch), *details[1:]), x, y, w, h)]

    def _draw(self, number, color, kind, *details):
        if kind == "cover":
            width, height, data = shapes.cover(*details)
        else:
            width, height, alpha = getattr(shapes, kind)(*details)
            data = bytearray(bytes((*self.theme.rgb[color], 0)) * (width * height))
            data[3::4] = alpha
        return self._send(number, f"f=32,o=z,s={width},v={height}", zlib.compress(data, 1))
