"""Terminal basics: colours from the user's theme, a drawing canvas, pictures, keys and mouse."""

import base64
import fcntl
import os
import re
import select
import signal
import struct
import sys
import termios
import tty
import unicodedata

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

    Accent and key colours are the terminal's own green and yellow. The softer
    shades are mixed from the colours the terminal reports; until it answers
    (or if it never does) plain ANSI colours are used.
    """

    QUERY = "\033]10;?\033\\\033]11;?\033\\\033]4;2;?\033\\"

    def __init__(self):
        self.colors = {}
        self._build()

    def learn(self, name, rgb):
        """Returns True when the colour is new."""
        if self.colors.get(name) == rgb:
            return False
        self.colors[name] = rgb
        self._build()
        return True

    def _build(self):
        self.codes = {
            "bold": "1", "accent": "32", "key": "33", "muted": "90", "line": "90",
            "solid": "32;7", "tint": "7", "cover": "",
        }
        if len(self.colors) == 3:
            fg, bg, accent = (self.colors[k] for k in ("fg", "bg", "accent"))
            self.codes.update(
                muted="38;2;%d;%d;%d" % mix(bg, fg, 0.62),
                line="38;2;%d;%d;%d" % mix(bg, accent, 0.28),
                tint="48;2;%d;%d;%d" % mix(bg, accent, 0.16),
                cover="48;2;%d;%d;%d" % mix(bg, accent, 0.07),
            )

    def sgr(self, style):
        codes = [self.codes[name] for name in style.split()]
        return "\033[" + ";".join(["0", *filter(None, codes)]) + "m"


# --------------------------------------------------------------------- canvas


class Canvas:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.rows = [[(" ", "")] * width for _ in range(height)]
        self.spots = []  # clickable areas
        self.image = None  # (cover, x, y, columns, rows)

    def put(self, x, y, text, style="", width=None, click=None):
        """Write text, cut to width. Returns the column after it."""
        limit = self.w if width is None else min(self.w, x + width)
        if not 0 <= y < self.h or x < 0:
            return x
        start, row = x, self.rows[y]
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

    def box(self, x, y, w, h, title="", style="line"):
        self.put(x, y, "┌" + "─" * (w - 2) + "┐", style)
        for i in range(1, h - 1):
            self.put(x, y + i, "│", style)
            self.put(x + w - 1, y + i, "│", style)
        self.put(x, y + h - 1, "└" + "─" * (w - 2) + "┘", style)
        if title:
            self.put(x + 1, y, f" {title} ", "accent", w - 2)

    def click(self, x, y, w, h, action):
        """action(column inside the area) runs when the area is clicked."""
        self.spots.append((x, y, w, h, action))

    def hit(self, x, y):
        for sx, sy, w, h, action in reversed(self.spots):
            if sx <= x < sx + w and sy <= y < sy + h:
                return lambda: action(x - sx)
        return None

    def text(self):
        return "\n".join("".join(ch for ch, _ in row) for row in self.rows)


# ---------------------------------------------------------------------- input

KEYS = {
    b"\033[A": "up", b"\033[B": "down", b"\033[C": "right", b"\033[D": "left",
    b"\033OA": "up", b"\033OB": "down", b"\033OC": "right", b"\033OD": "left",
    b"\033[H": "home", b"\033[F": "end", b"\033OH": "home", b"\033OF": "end",
    b"\033[1~": "home", b"\033[4~": "end", b"\033[3~": "del", b"\033[5~": "pgup", b"\033[6~": "pgdn",
    b"\r": "enter", b"\n": "enter", b"\t": "tab", b"\x7f": "backspace", b"\x08": "backspace",
    b"\x15": "ctrl+u", b"\x17": "ctrl+w",
}
COLOR_NAMES = {b"10": "fg", b"11": "bg", b"4;2": "accent"}

_MOUSE = re.compile(rb"\033\[<(\d+);(\d+);(\d+)([Mm])")
_COLOR = re.compile(rb"\033\](10|11|4;2);rgba?:([0-9a-fA-F]+)/([0-9a-fA-F]+)/([0-9a-fA-F]+)")
_OSC = re.compile(rb"\033\][^\033\a]*(?:\033\\|\a)")
_IMAGE = re.compile(rb"\033_[^\033]*\033\\")
_ESCAPE = re.compile(rb"\033(?:\[[0-?]*[ -/]*[@-~]|O[A-Za-z])")


def parse(data):
    """Bytes -> (events, unfinished rest).

    Events are ("key", name), ("click", x, y), ("wheel", step), ("color", name, rgb)
    and ("images",) when the terminal says it can show pictures.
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

    # Pictures use the kitty graphics protocol, under one number for this app.
    IMAGE = 7114
    ASK_IMAGES = f"\033_Gi={IMAGE},s=1,v=1,a=q,t=d,f=24;AAAA\033\\"
    HIDE_IMAGE = f"\033_Ga=d,d=i,i={IMAGE},q=2\033\\"
    FORGET_IMAGE = f"\033_Ga=d,d=I,i={IMAGE},q=2\033\\"

    def __init__(self):
        self.fd = sys.stdin.fileno()
        self.out = sys.stdout.fileno()
        self.theme = Theme()
        self.images = False  # known once the terminal has answered
        self.shown = []
        self.shown_codes = None
        self.shown_image = None
        self.sent_cover = None

    def __enter__(self):
        self.saved = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        mode = termios.tcgetattr(self.fd)
        mode[0] &= ~(termios.IXON | termios.ICRNL)
        mode[6][termios.VSUSP] = b"\0"  # Ctrl+Z would leave a broken screen
        termios.tcsetattr(self.fd, termios.TCSANOW, mode)
        self.write(self.ENTER + self.ASK_IMAGES)
        return self

    def __exit__(self, *_):
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)  # nothing may interrupt the cleanup
        try:
            self.write((self.FORGET_IMAGE if self.images else "") + self.LEAVE)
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

    def cell(self):
        """Width of a character divided by its height, for undistorted pictures."""
        lines, columns, width, height = struct.unpack("HHHH", fcntl.ioctl(self.out, termios.TIOCGWINSZ, bytes(8)))
        return (width / columns) / (height / lines) if width and height else 0.5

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
        """Write only the rows that changed, and the picture when it did."""
        out = []
        resized = len(self.shown) != canvas.h or len(self.shown[0]) != canvas.w
        if resized or self.shown_codes != self.theme.codes:
            self.shown, self.shown_codes = [None] * canvas.h, self.theme.codes
        if self.shown_image and (resized or self.shown_image != canvas.image):
            out.append(self.HIDE_IMAGE)
            self.shown_image = None
        for y, row in enumerate(canvas.rows):
            if row == self.shown[y]:
                continue
            out.append(f"\033[{y + 1};1H")
            style = None
            for ch, cell_style in row:
                if cell_style != style:
                    style = cell_style
                    out.append(self.theme.sgr(style))
                out.append(ch)
        if canvas.image and not self.shown_image:
            cover, x, y, columns, rows = canvas.image
            if self.sent_cover is not cover:
                out.append(self._picture(cover.png))
                self.sent_cover = cover
            out.append(f"\033[{y + 1};{x + 1}H\033_Ga=p,i={self.IMAGE},p=1,c={columns},r={rows},C=1,q=2\033\\")
            self.shown_image = canvas.image
        if out:
            self.write("\033[?2026h" + "".join(out) + "\033[0m\033[?2026l")
        self.shown = canvas.rows

    def _picture(self, png):
        """Hands a picture to the terminal, in pieces of the size the protocol allows."""
        data = base64.standard_b64encode(png).decode()
        pieces = [data[i : i + 4096] for i in range(0, len(data), 4096)]
        out = []
        for i, piece in enumerate(pieces):
            head = f"a=t,f=100,t=d,i={self.IMAGE},q=2," if i == 0 else ""
            out.append(f"\033_G{head}m={int(i < len(pieces) - 1)};{piece}\033\\")
        return self.FORGET_IMAGE + "".join(out)
