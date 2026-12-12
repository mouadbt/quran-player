"""Draws the three screens: First launch, Library and Now Playing."""

from functools import lru_cache

from .config import CHOICES, DESCENDING
from .term import Canvas, clip, text_width

MIN_WIDTH, MIN_HEIGHT = 60, 16
BARS = 22
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

STAR = [
    (128, 10), (154.8, 63.3), (211.4, 44.6), (192.7, 101.2), (246, 128), (192.7, 154.8), (211.4, 211.4),
    (154.8, 192.7), (128, 246), (101.2, 192.7), (44.6, 211.4), (63.3, 154.8), (10, 128), (63.3, 101.2),
    (44.6, 44.6), (101.2, 63.3),
]


def draw(app, w, h):
    c = Canvas(w, h)
    if w < MIN_WIDTH or h < MIN_HEIGHT:
        c.put(1, 0, "Make the window a bit bigger.", "key")
        return c
    c.put(c.put(1, 0, "~/quran ", "accent bold"), 0, "$ tilawa", "muted")
    c.put(1, 1, "─" * (w - 2), "line")
    c.put(1, h - 2, "─" * (w - 2), "line")
    {"setup": setup, "library": library, "playing": playing}[app.screen](app, c)
    if app.busy and app.busy.visible:
        waiting(app.busy, c)
    return c


def waiting(task, c):
    """Greys out the screen, takes away everything clickable and shows what is going on."""
    for row in c.rows:
        row[:] = [(ch, "line" if style == "line" else "muted") for ch, style in row]
    c.spots.clear()
    c.image = None
    w, h = 52, 7 if task.total else 5
    x, y = (c.w - w) // 2, (c.h - h) // 2
    c.fill(x - 1, y, w + 2, h, "")
    c.box(x, y, w, h, style="accent")
    at = c.put(x + 3, y + 1, SPINNER[int(task.age * 10) % len(SPINNER)], "accent bold") + 1
    c.put(at, y + 1, task.label, "bold")
    if task.total:
        done = len(task.finished)
        count = f"{done} / {task.total}"
        c.put(x + w - 3 - len(count), y + 1, count, "accent")
        bar(c, x + 3, y + 3, w - 6, done / task.total)
    c.put(x + 3, y + h - 2, "Please wait. Ctrl+C quits.", "muted")


# --------------------------------------------------------------- shared pieces


def clock(seconds):
    if seconds is None:
        return "--:--"
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


def tabs(app, c):
    x = c.w - 1
    for name, screen in ((" 2 Library ", "library"), (" 1 Now Playing ", "playing")):
        x -= len(name)
        style = "solid bold" if app.screen == screen else "muted"
        c.put(x, 0, name, style, click=lambda _, screen=screen: app.show(screen))
        x -= 1


def footer(c, hints):
    """As many hints as fit; the last one always stays."""
    room = c.w - 2
    size = lambda hint: text_width(" ".join(hint)) + 3
    *hints, last = hints
    room -= size(last) - 3
    x = 1
    for hint in hints:
        room -= size(hint)
        if room < 0:
            break
        x = c.put(c.put(x, c.h - 1, hint[0], "key") + 1, c.h - 1, hint[1], "muted") + 3
    c.put(c.put(x, c.h - 1, last[0], "key") + 1, c.h - 1, last[1], "muted")


def button(c, x, y, label, on, action):
    w = len(label) + 4
    if on:
        c.fill(x, y, w, 3, "tint")
    c.box(x, y, w, 3, style="accent" if on else "line")
    c.put(x + 1, y + 1, f" {label} ", "tint accent" if on else "muted")
    c.click(x, y, w, 3, lambda _: action())
    return x + w


def scroll(selected, top, rows, total):
    """First visible row that keeps the selected one in view."""
    top = max(min(top, selected), selected - rows + 1)
    return max(0, min(top, total - rows))


def progress(app, c, x, y, w):
    position, length = app.player.state["time-pos"], track_length(app)
    bar(c, x, y, w, (position or 0) / length if length else 0)
    c.click(x, y, w, 1, lambda column: app.seek_to(column / w))


def bar(c, x, y, w, fraction):
    done = round(w * min(1, fraction))
    c.put(x, y, "━" * done, "accent")
    if done < w:
        c.put(x + done, y, ("╺" if done else "━") + "━" * (w - done - 1), "line")


def track_length(app):
    return app.player.state["duration"] or (app.now.length if app.now else None)


def playing_icon(app):
    return "‖" if app.player.state["pause"] else "▶"


def field(c, x, y, w, text, placeholder, active):
    """Text input. Shows the end of a long text."""
    room = w - 1
    while text_width(text) > room:
        text = text[1:]
    end = c.put(x, y, text, "", w) if text else x
    if active:
        c.put(end, y, " ", "solid")
        end += 1
    if not text:
        c.put(end, y, placeholder, "muted", w - (end - x))


# --------------------------------------------------------------------- library


def library(app, c):
    tabs(app, c)
    mini = c.h >= 22
    search_row(app, c, 2)
    table(app, c, 5, c.h - 7 - (3 if mini else 0))
    if mini:
        mini_player(app, c, c.h - 5)
    footer(c, [
        ("/", "search"), ("o", "sort"), ("O", "reverse"), ("j/k", "move"), ("enter", "play"),
        ("space", "pause"), ("s", "shuffle"), ("f", "folders"), ("1", "now playing"), ("q", "quit"),
    ])


def search_row(app, c, y):
    sort, shuffle = app.cfg["sort"], app.cfg["shuffle"]
    sorts = []
    for name in CHOICES["sort"]:
        down = app.cfg["descending"] if name == sort else DESCENDING[name]
        sorts.append((f"{name} {'↓' if down else '↑'}", name == sort, lambda name=name: app.set_sort(name)))
    mixer = ("shuffle: on" if shuffle else "shuffle: off", shuffle, app.toggle_shuffle)
    active = [button for button in sorts if button[1]]
    # The widest set of buttons that leaves room to type.
    for buttons in ([*sorts, mixer], [*active, mixer], active):
        width = 6 + sum(len(label) + 5 for label, _, _ in buttons)
        if c.w - 2 - width >= 28:
            break
    search = c.w - 2 - width
    c.box(1, y, search, 3, style="accent")
    c.click(1, y, search, 3, lambda _: app.start_search())
    x = c.put(c.put(3, y + 1, "/", "key") + 1, y + 1, "search", "muted") + 1
    field(c, x, y + 1, search - x, app.query, "name", app.typing)
    x = c.put(search + 2, y + 1, "sort", "muted") + 1
    for label, on, action in buttons:
        x = button(c, x, y, label, on, action) + 1


def table(app, c, y, h):
    c.box(1, y, c.w - 2, h, f"Library · {len(app.shown)} shown")
    columns = 5, 14, 26
    for x, name in zip(columns, ("Length", "Created", "File")):
        c.put(x, y + 1, name, "muted")
    c.put(2, y + 2, "─" * (c.w - 4), "line")
    app.page = rows = h - 4
    app.top = scroll(app.sel, app.top, rows, len(app.shown))
    if not app.shown:
        c.put(5, y + 3, empty_note(app), "muted", c.w - 8)
    for i, track in enumerate(app.shown[app.top : app.top + rows], app.top):
        row = y + 3 + i - app.top
        selected, current = i == app.sel, app.now and app.now.path == track.path
        style = "tint accent" if selected else "accent bold" if current else ""
        if selected:
            c.fill(2, row, c.w - 4, 1, style)
        c.put(3, row, playing_icon(app) if current else ">" if selected else " ", style)
        c.put(columns[0], row, clock(track.length), style)
        c.put(columns[1], row, track.date, style)
        end = c.put(columns[2], row, track.file, style, c.w - 3 - columns[2])
        if track.sub and end < c.w - 8:
            c.put(end + 2, row, track.sub + "/", "tint muted" if selected else "muted", c.w - 5 - end)
        c.click(2, row, c.w - 4, 1, lambda _, i=i: app.click_track(i))


def empty_note(app):
    if app.busy:
        return ""
    if app.tracks:
        return "No surah matches. Clear the search."
    if app.missing:
        return "Folder not found: " + ", ".join(app.missing)
    return "No audio files found. Press f to change the folders."


def mini_player(app, c, y):
    c.box(1, y, c.w - 2, 3)
    if not app.now:
        c.put(3, y + 1, "Nothing playing", "muted")
        return
    times = f"{clock(app.player.state['time-pos'] or 0)} / {clock(track_length(app))}"
    label = clip(f"{playing_icon(app)} {app.now.label}", max(12, (c.w - 10) // 2))
    x = c.put(3, y + 1, label, "accent bold")
    c.click(3, y + 1, x - 3, 1, lambda _: app.show("playing"))
    progress(app, c, x + 2, y + 1, c.w - 3 - len(times) - 2 - (x + 2))
    c.put(c.w - 3 - len(times), y + 1, times, "muted")


# ----------------------------------------------------------------- now playing


def playing(app, c):
    tabs(app, c)
    y, h = 2, c.h - 4
    app.queue_visible = app.cfg["queue"] and c.w >= 76
    if app.queue_visible:
        left = min(44, c.w * 3 // 8)
        queue(app, c, 1, y, left, h)
    else:
        left = 7
        c.box(1, y, left, h)
        c.put(2, y + 1, "  »  ", "tint accent", click=lambda _: app.toggle_queue())
        if app.now:
            total = str(len(app.queue))
            c.put(2, y + 3, str(app.pos + 1).zfill(len(total)).center(5), "accent bold")
            c.put(2, y + 4, f"/{total}".center(5), "muted")
    panel(app, c, left + 2, y, c.w - left - 3, h)
    footer(c, [
        ("space", "play/pause"), ("← →", "seek"), ("n/p", "next/prev"), ("j/k", "queue"), ("enter", "play"),
        ("tab", "hide queue" if app.cfg["queue"] else "show queue"), ("r", "repeat"), ("s", "shuffle"),
        ("v", "view"), ("2", "library"), ("q", "quit"),
    ])


def queue(app, c, x, y, w, h):
    place = f" {app.pos + 1}/{len(app.queue)}" if app.now else ""
    c.box(x, y, w, h, f"Queue{place}")
    c.put(x + w - 5, y, " « ", "key", click=lambda _: app.toggle_queue())
    app.page = rows = h - 2
    app.queue_top = scroll(app.queue_sel, app.queue_top, rows, len(app.queue))
    if not app.queue:
        c.put(x + 2, y + 1, "Empty", "muted")
    numbered = any(t.num for t in app.queue)
    for i, track in enumerate(app.queue[app.queue_top : app.queue_top + rows], app.queue_top):
        row = y + 1 + i - app.queue_top
        selected, current = i == app.queue_sel, i == app.pos
        style = "accent bold" if current else "muted" if app.now and i < app.pos else ""
        if selected:
            style = f"tint {style or 'accent'}" if current or not style else "tint accent"
            c.fill(x + 1, row, w - 2, 1, style)
        c.put(x + 2, row, playing_icon(app) if current else ">" if selected else " ", style)
        start = x + 4
        if numbered:
            c.put(start, row, track.num, style)
            start += 4
        length = clock(track.length)
        c.put(start, row, track.title, style, x + w - 3 - len(length) - start)
        c.put(x + w - 2 - len(length), row, length, style)
        c.click(x + 1, row, w - 2, 1, lambda _, i=i: app.play_queued(i))


def panel(app, c, x, y, w, h):
    c.box(x, y, w, h, "Now Playing")
    at = x + w - 1
    for view in ("off", "bars", "cover"):
        at -= len(view) + 2
        style = "tint accent" if app.cfg["view"] == view else "muted"
        c.put(at, y, f" {view} ", style, click=lambda _, view=view: app.set_view(view))
        at -= 1

    below = 9  # rows under the picture, its gap included
    view = app.cfg["view"]
    picture = min(max(16, h * 2 // 5), h - 4 - below) if view != "off" else 0
    if picture < 6:
        picture = 0
    row = y + 1 + (h - 2 - picture - below + (0 if picture else 1)) // 2
    middle = lambda width: x + max(1, (w - width) // 2)
    if picture:
        (cover if view == "cover" else bars)(app, c, x, w, row, picture)
        row += picture
    row += 1

    name = clip(app.now.file if app.now else "Nothing playing", w - 6)
    c.put(middle(text_width(name)), row, name, "bold" if app.now else "muted")
    row += 2

    edge = min(5, w // 12)
    left, width = x + edge, w - 2 * edge
    position, length = app.player.state["time-pos"] if app.now else None, track_length(app)
    progress(app, c, left, row, width)
    c.put(left, row + 1, clock(position or 0), "accent")
    rest = f"-{clock(max(0, int(length) - int(position or 0)))} / {clock(length)}" if length else "--:--"
    c.put(left + width - len(rest), row + 1, rest, "muted")
    row += 3

    paused = not app.now or app.player.state["pause"]
    controls = (
        ("|◀", "", app.previous), ("«", "", lambda: app.seek(-10)),
        (" ▶  " if paused else " || ", "solid bold", app.toggle_pause),
        ("»", "", lambda: app.seek(10)), ("▶|", "", app.next),
    )
    at = middle(sum(len(text) for text, _, _ in controls) + 4 * 4)
    for text, style, action in controls:
        at = c.put(at, row, text, style, click=lambda _, action=action: action()) + 4
    row += 2

    cfg = app.cfg
    options = (
        (f"repeat: {cfg['repeat']}", cfg["repeat"] != "off", app.next_repeat),
        (f"shuffle: {'on' if cfg['shuffle'] else 'off'}", cfg["shuffle"], app.toggle_shuffle),
    )
    at = middle(sum(len(text) for text, _, _ in options) + 3)
    for text, on, action in options:
        at = c.put(at, row, text, "accent" if on else "muted", click=lambda _, action=action: action()) + 3


def cover(app, c, x, w, y, h):
    """The picture of the file in its own shape, or the star when there is none."""
    size = h - 2
    art = app.cover
    if app.now and app.images and art and art.png:
        shape = art.width / art.height / app.cell  # columns per row
        rows = min(size, max(1, int((w - 8) / shape)))
        columns = max(1, round(rows * shape))
        left, top = x + (w - columns) // 2, y + 1 + (size - rows) // 2
        c.box(left - 1, top - 1, columns + 2, rows + 2)
        c.image = art, left, top, columns, rows
        return
    left = x + (w - 2 * h) // 2 + 1
    c.box(left, y, 2 * size + 2, h)
    for i, line in enumerate(star(size)):
        c.put(left + 1, y + 1 + i, line, "cover accent")


@lru_cache(maxsize=8)
def star(rows):
    """The eight-point star as braille text, rows high and twice as wide."""
    side = rows * 4
    scale = side / 274
    dots = set()
    points = [((px + 9) * scale, (py + 9) * scale) for px, py in STAR]
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for i in range(steps + 1):
            dots.add((int(x0 + (x1 - x0) * i / steps), int(y0 + (y1 - y0) * i / steps)))
    bits = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))
    cell = lambda cx, cy: sum(
        bits[dy][dx] for dy in range(4) for dx in range(2) if (cx * 2 + dx, cy * 4 + dy) in dots
    )
    return ["".join(chr(0x2800 + cell(cx, cy)) for cx in range(rows * 2)) for cy in range(rows)]


def bars(app, c, x, w, y, h):
    if app.bars_note:
        c.put(x + max(1, (w - len(app.bars_note)) // 2), y + h // 2, app.bars_note, "muted")
        return
    count = min(BARS, (w - 3) // 3)
    levels = (app.levels or [0.0] * BARS)[:count]
    left = x + (w - 3 * count + 1) // 2
    for i, level in enumerate(levels):
        eighths = max(1, round(min(1, level) * h * 8))
        for row in range(h):
            part = min(8, eighths - 8 * row)
            if part > 0:
                c.put(left + 3 * i, y + h - 1 - row, " ▁▂▃▄▅▆▇█"[part] * 2, "accent")


# ---------------------------------------------------------------- first launch


def setup(app, c):
    w = min(86, c.w - 4)
    x = (c.w - w) // 2
    rows = max(2, min(10, c.h - 16))
    y = max(2, (c.h - rows - 11) // 2)
    c.put(x, y, "Where are your Quran files?", "accent bold")
    c.put(x, y + 1, "Add one or more folders. Subfolders are included.", "muted")
    y += 2 if c.h < 20 else 3

    add = 9
    c.box(x, y, w - add - 1, 3, style="accent")
    c.put(x + 2, y + 1, ">", "key")
    field(c, x + 4, y + 1, w - add - 6, app.path, "~/path/to/folder", True)
    button(c, x + w - add, y, "+ add", True, app.add_folder)
    y += 3

    c.box(x, y, w, rows + 2)
    if not app.folders:
        c.put(x + 2, y + 1, "No folders yet.", "muted")
    top = scroll(app.folder_sel, 0, rows, len(app.folders))
    for i, (path, info) in enumerate(app.folders[top : top + rows], top):
        row = y + 1 + i - top
        back = "tint " if i == app.folder_sel else ""
        c.fill(x + 1, row, w - 2, 1, back)
        c.put(x + 2, row, "■", back + "accent")
        at = x + w - 6 - len(info)
        c.put(x + 4, row, path, back, at - x - 6)
        c.put(at, row, info, back + "muted")
        c.put(x + w - 5, row, " ✕ ", back + "key", click=lambda _, i=i: app.remove_folder(i))
    y += rows + 2

    count = len(app.folders)
    go = " scan and continue → "
    summary = app.note or f"{count} folder{'' if count == 1 else 's'}"
    c.put(x, y, summary, "key" if app.note else "muted", w - len(go) - 2)
    c.put(x + w - len(go), y, go, "solid bold" if count else "muted", click=lambda _: app.finish_setup())
    footer(c, [
        ("tab", "complete path"), ("enter", "add"), ("↑ ↓", "select"), ("del", "remove"),
        ("enter on empty", "continue"), ("esc", "back" if app.cfg["folders"] else "quit"),
    ])
