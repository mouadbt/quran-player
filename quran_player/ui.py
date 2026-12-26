"""Draws the app: the player, the list next to it and the status line below.

A terminal at heart (one font, a prompt, a status line, keys written on the
buttons) in the shapes and tones of Material 3 Expressive. Surfaces fill the
window edge to edge and share one gap, so no lines are needed.
"""

import textwrap

from .term import Big, Canvas, clip, text_width

MIN_WIDTH, MIN_HEIGHT = 60, 16
BARS = 22
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
PILL = Canvas.PILL
INNER = 0.35  # radius where two parts of a group meet
MARK = -0.4  # the mark of a row reaches this far into the free rows around it

# Icons of the Nerd Fonts. A space after one gives it room to be two columns wide.
PLAY, PAUSE, PREVIOUS, NEXT = "\U000f040a ", "\U000f03e4 ", "\U000f04ae ", "\U000f04ad "
CLOSE = "\U000f0156 "

# What the order is called going down and going up.
ORDERS = {"date": ("newest", "oldest"), "name": ("z to a", "a to z"), "length": ("longest", "shortest")}

HELP = (
    ("space", "play or pause"), ("← →", "10 s back or on"), ("p n", "previous, next"),
    ("s", "shuffle"), ("r", "repeat off, all, one"), ("v", "cover, bars, off"),
    ("tab", "show or hide the list"), ("/", "search"), ("o O", "sort, turn around"),
    ("j k", "move in the list"), ("enter", "play the selected"), ("1 2", "queue, library"),
    ("f", "change folders"), ("q", "quit"),
)


def draw(app, w, h):
    c = Canvas(w, h, app.images, app.big)
    if w < MIN_WIDTH or h < MIN_HEIGHT:
        c.put(1, 0, "Make the window a bit bigger.", "accent")
        return c
    foot = 3 if h >= 28 else 1
    body = h - foot
    if app.screen == "setup":
        setup(app, c, w, body)
    elif app.alone and body >= 23:
        wide = min(w, 110)
        player(app, c, (w - wide) // 2, 0, wide, body)
    elif w >= 100 and body >= 25:
        side = max(42, min(80, w * 2 // 5))
        player(app, c, 0, 0, side, body)
        browser(app, c, side, 0, w - side, body)
    elif body >= 36:
        flat_player(app, c, 0, 0, w, 12)
        browser(app, c, 0, 12, w, body - 12)
    else:
        app.alone = False  # no room for a player of its own
        browser(app, c, 0, 0, w, body - 3)
        strip(app, c, 0, body - 3, w)
    if app.busy and app.busy.visible:
        waiting(app.busy, c, body, foot)
    else:
        status(app, c, body, foot)
        if app.help:
            help_sheet(app, c)
    return c


# ---------------------------------------------------------------- status line


def status(app, c, y, h):
    """The way to all keys, the most useful ones, and where you are."""
    line, right = y + h // 2, c.w
    chunky = h == 3  # else there is only room for words
    pad = 3 if chunky else 1
    high = "high " if chunky else ""
    left = 1
    if app.screen != "setup":
        left = 2 * pad + 10
        if chunky:
            c.surface(0, y, left, h, "high", PILL)
        c.put(c.put(pad, line, "?", f"{high}accent bold") + 1, line, "all keys", f"{high}bold")
        c.click(0, y, left, h, lambda _: app.toggle_help())
        left += 2

    if app.screen == "setup":
        back = "back" if app.cfg["folders"] else "quit"
        hints = (("tab", "complete"), ("enter", "add"), ("del", "remove"), ("esc", back))
    else:
        for key, name, screen, radius in (
            ("2", "library", "library", (INNER, PILL)), ("1", "queue", "queue", (PILL, INNER)),
        ):
            width = len(name) + 2 + 2 * pad
            right -= width
            here = app.screen == screen and not app.alone
            tone = "" if not chunky else "main" if here else "card"
            if chunky:
                c.surface(right, y, width, h, tone, PILL if here else radius)
            c.put(right + pad, line, key, f"{tone} accent bold")
            c.put(right + pad + 2, line, name, f"{tone} bold" if here else f"{tone} muted")
            c.click(right, y, width, h, lambda _, screen=screen: app.show(screen))
        if app.typing:
            hints = (("enter", "play"), ("↑ ↓", "choose"), ("esc", "clear"))
        else:
            hints = (("space", "pause" if app.moving else "play"), ("/", "search"), ("← →", "seek"),
                     ("enter", "play selected"), ("tab", "show list" if app.alone else "hide list"))
    for key, what in hints:
        if left + len(key) + len(what) + 3 > right:
            break
        left = c.put(c.put(left, line, key, "accent") + 1, line, what, "muted") + 3


def waiting(task, c, y, h):
    """Takes the place of the status line. Nothing can be clicked until it is over."""
    c.spots.clear()
    c.surface(0, y, c.w, h, "main", PILL, gap=0.2 if h == 3 else 0)
    y += h // 2
    left = c.put(3, y, SPINNER[int(task.age * 10) % len(SPINNER)], "main accent bold") + 1
    left = c.put(left, y, task.label, "main bold") + 2
    right = c.w - 3
    if task.total:
        count = f"{len(task.finished)} / {task.total}"
        right -= len(count)
        c.put(right, y, count, "main muted")
        wave(c, left, y, right - left - 2, len(task.finished) / task.total, True, "main")
    else:
        c.put(right - 12, y, "ctrl+c quits", "main muted")


def help_sheet(app, c):
    for row in c.rows:
        row[:] = [(" " if isinstance(ch, Big) else ch, "dim") for ch, _ in row]
    for stuff in (c.spots, c.shapes, c.large_rows):
        stuff.clear()
    columns = 1 if c.h >= 26 else 2
    per = -(-len(HELP) // columns)
    w, h = (38, per + 6) if columns == 1 else (60, per + 4)
    x, y = (c.w - w) // 2, (c.h - h) // 2
    c.fill(x, y, w, h, c._style("high"))
    c.surface(x, y, w, h, "high")
    if columns == 1:
        c.put(x + 3, y + 2, "all keys", "high bold")
    for i, (key, what) in enumerate(HELP):
        left, row = x + 3 + i // per * 29, y + h - per - 2 + i % per
        c.put(left, row, key, "high accent bold")
        c.put(left + 7, row, what, "high")
    c.click(0, 0, c.w, c.h, lambda _: app.toggle_help())


# --------------------------------------------------------------- shared pieces


def clock(seconds):
    if seconds is None:
        return "--:--"
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


def track_length(app):
    return app.player.state["duration"] or (app.now.length if app.now else None)


def played(app):
    """How much of the file has been played, 0 to 1."""
    length = track_length(app)
    return min(1, (app.player.state["time-pos"] or 0) / length) if app.now and length else 0


def icon(c, x, y, w, h, name, style):
    """In the middle of an area, three rows high where the terminal can."""
    if c.big and h >= 3 and w >= 6:
        c.large_icon(x + (w - 6) // 2, y + (h - 3) // 2, name, style)
    else:
        c.put(x + (w - 2) // 2, y + h // 2, name, style)


def progress(app, c, x, y, w, on):
    wave(c, x, y, w, played(app), app.moving, on)
    c.click(x, y, w, 1, lambda column: app.seek_to(column / w))


def wave(c, x, y, w, fraction, moving, on):
    """Waves while something moves, straight when it rests."""
    if w < 4:
        return
    if c.images:
        c.shapes.append(("wave", x, y, w, 1, fraction, moving))
        return
    done = round(w * min(1, fraction))
    c.put(x, y, "━" * done, f"{on} accent")
    c.put(x + done, y, "─" * (w - done), f"{on} dim")


def field(c, x, y, w, text, placeholder, active, on):
    """Text input. Shows the end of a long text."""
    while text_width(text) > w - 1:
        text = text[1:]
    end = c.put(x, y, text, on, w) if text else x
    if not text:
        c.put(end + active, y, placeholder, f"{on} muted", w - 1)
    if active:
        c.put(end, y, "█", f"{on} accent")


def scroll(selected, top, rows, total):
    """First visible row that keeps the selected one in view."""
    top = max(min(top, selected), selected - rows + 1)
    return max(0, min(top, total - rows))


# --------------------------------------------------------------------- player


def player(app, c, x, y, w, h):
    """Upright: poster, progress, buttons. Everything as wide as the poster."""
    below = 10
    poster(app, c, x, y, w, h - below)
    controls(app, c, x, y + h - below, w)


def flat_player(app, c, x, y, w, h):
    """Lying: the poster on the left, the rest on the right."""
    side = w * 42 // 100
    poster(app, c, x, y, side, h)
    controls(app, c, x + side, y + h - 10, w - side)


def controls(app, c, x, y, w):
    """Ten rows: progress and times (two), the big buttons (five), the switches (three)."""
    progress(app, c, x + 1, y, w - 2, "")
    c.put(x + 1, y + 1, clock((app.now and app.player.state["time-pos"]) or 0), "accent bold")
    length = clock(track_length(app))
    c.put(x + w - 1 - len(length), y + 1, length, "muted")

    side = w // 4
    main = w - 2 * side
    y += 2
    c.surface(x, y, main, 5, "solid", 1.3 if app.moving else PILL)  # rounder while it rests
    icon(c, x, y, main, 5, PAUSE if app.moving else PLAY, "solid")
    c.click(x, y, main, 5, lambda _: app.toggle_pause())
    for left, name, action in ((x + main, PREVIOUS, app.previous), (x + main + side, NEXT, app.next)):
        c.surface(left, y, side, 5, "main", PILL)
        icon(c, left, y, side, 5, name, "main")
        c.click(left, y, side, 5, lambda _, action=action: action())
    y += 5

    cfg = app.cfg
    switches = (
        ("s", "shuffle", cfg["shuffle"], app.toggle_shuffle),
        ("r", "repeat one" if cfg["repeat"] == "one" else "repeat", cfg["repeat"] != "off", app.next_repeat),
        ("v", {"off": "plain"}.get(cfg["view"], cfg["view"]), False, lambda: app.set_view(app.cycle("view"))),
    )
    edges = [x + w * i // 3 for i in range(4)]
    for i, (key, name, on, action) in enumerate(switches):
        left, width = edges[i], edges[i + 1] - edges[i]
        tone = "third" if on else "card"
        radius = PILL if on else (INNER if i else PILL, INNER if i < 2 else PILL)
        c.surface(left, y, width, 3, tone, radius)
        name = clip(name, width - 6)
        at = left + (width - text_width(name) - 2) // 2
        c.put(at, y + 1, key, f"{tone} {'second' if on else 'accent'} bold")
        c.put(at + 2, y + 1, name, f"{tone} bold" if on else f"{tone} muted")
        c.click(left, y, width, 3, lambda _, action=action: action())


def poster(app, c, x, y, w, h):
    """The one loud thing: the number and name of the surah on its star, cover or bars."""
    c.surface(x, y, w, h, "main")
    view, now, art = app.cfg["view"], app.now, app.cover
    left, inner = x + 3, w - 6
    big = c.big and inner >= 20
    title = now.title if now else "Nothing playing"
    # Big letters stand alone, so scripts that join theirs stay at normal size.
    if big and all(ch < "\u0370" for ch in title):
        size = 2
        lines = textwrap.wrap(title, inner // 2)
        room = max(1, (h - 4) // 2)
        if len(lines) > min(3, room) or max(map(len, lines)) > inner // 2:
            size, lines = 1, [title]
    else:
        size, lines = 1, [title]
    note = now.sub if now else "press enter on a recording"
    number = now.num.lstrip("0") if now else ""

    barred = view == "bars" and bool(app.levels or app.bars_note)  # they rest while nothing plays
    covered = bool(now and view == "cover" and c.images and art and art.png)
    if covered:
        c.shapes.append(("cover", x, y, w, h, "", art))
        c.shapes.append(("shade", x, y, w, h, "on-solid"))
    elif (view == "cover" or view == "bars" and not barred) and c.images:
        c.shapes.append(("star", x, y, w, h, "deep"))

    row = y + h - 2
    if note:
        c.put(left, row, note, "main muted", inner)
        row -= 1
    for line in reversed(lines):
        row -= size - 1
        if size == 2:
            c.large(left, row, line, "main bold", 2)
        else:
            c.put(left, row, line, "main bold", inner)
        row -= 1
    free = row - y  # rows between the upper edge and the title
    if barred:
        above = 5 if number and big and free >= 14 else 0  # the number moves to the top
        if above:
            c.large(left, y + 1, number, "main accent bold", 4)
        bars(app, c, left, y + 1 + above, inner, free - 1 - above)
    elif number and not covered:
        scale = min(6, free - 1, inner // 3) if big else 1
        if scale > 1:
            c.large(left, row - scale + 1, number, "main accent bold", scale)
        elif free > 1:
            c.put(left, row, number, "main accent bold")


def bars(app, c, x, y, w, h):
    if h < 2:
        return
    if app.bars_note:
        c.put(x, y, app.bars_note, "main muted", w)
        return
    count = min(BARS, w // 2)
    levels = (app.levels or [0.0] * BARS)[:count]
    if c.images:
        c.shapes.append(("bars", x, y, w, h, tuple(round(level, 2) for level in levels)))
        return
    for i, level in enumerate(levels):
        eighths = max(2, round(min(1, level) * h * 8))
        for row in range(h):
            part = min(8, eighths - 8 * row)
            if part > 0:
                c.put(x + w * i // count, y + h - 1 - row, " ▁▂▃▄▅▆▇█"[part], "main accent")


def strip(app, c, x, y, w):
    """The player of small windows: one bar."""
    c.surface(x, y, w, 3, "main", PILL)
    c.surface(x, y, 9, 3, "solid", PILL)
    icon(c, x, y, 9, 3, PAUSE if app.moving else PLAY, "solid")
    line, left, right = y + 1, x + 11, x + w - 3
    if not app.now:
        c.put(left, line, "Nothing playing", "main muted")
    else:
        times = f"{clock(app.player.state['time-pos'] or 0)} / {clock(track_length(app))}"
        right -= len(times)
        c.put(right, line, times, "main muted")
        end = c.put(left, line, app.now.label, "main bold", (right - left) // 2)
        progress(app, c, end + 2, line, right - end - 4, "main")
    c.click(x, y, 9, 3, lambda _: app.toggle_pause())


# ----------------------------------------------------------------------- list


def browser(app, c, x, y, w, h):
    """A bar on top, the library or the queue below. Both look the same."""
    if app.screen == "queue":
        c.surface(x, y, w, 3, "card", PILL)
        c.put(x + 3, y + 1, "❯", "card accent bold")
        c.put(x + 5, y + 1, "queue", "card bold")
        count = f"{app.pos + 1} of {len(app.queue)}" if app.now else ""
        c.put(x + w - 3 - len(count), y + 1, count, "card muted")
    else:
        prompt(app, c, x, y, w)
    y, h = y + 3, h - 3
    c.surface(x, y, w, h, "card")
    x, y, w, h = x + 1, y + 1, w - 2, h - 2
    step = 2 if h >= 15 else 1  # a free row between two tracks, if there is room
    app.page = h = (h + step - 1) // step
    if app.screen == "queue":
        app.queue_top = scroll(app.queue_sel, app.queue_top, h, len(app.queue))
        if not app.queue:
            c.put(x + 2, y, "Empty until you play something.", "card muted", w - 4)
        rows(app, c, x, y, w, h, step, app.queue, app.queue_top, app.queue_sel, app.play_queued)
    else:
        app.top = scroll(app.sel, app.top, h, len(app.shown))
        if not app.shown:
            c.put(x + 2, y, empty_note(app), "card muted", w - 4)
        rows(app, c, x, y, w, h, step, app.shown, app.top, app.sel, app.click_track)


def prompt(app, c, x, y, w):
    """The search and the order, as one split button."""
    down = app.cfg["descending"]
    order, turn = ORDERS[app.cfg["sort"]][0 if down else 1], "↓" if down else "↑"
    ends = x + w - 6
    middle = ends - len(order) - 6
    tone = "high" if app.typing else "card"
    c.surface(x, y, middle - x, 3, tone, (PILL, INNER))
    c.surface(middle, y, ends - middle, 3, "card", INNER)
    c.surface(ends, y, 6, 3, "card", (INNER, PILL))
    c.put(c.put(middle + 2, y + 1, "o", "card accent bold") + 1, y + 1, order, "card muted")
    c.put(ends + 2, y + 1, turn, "card accent bold")
    c.click(x, y, middle - x, 3, lambda _: app.start_search())
    c.click(middle, y, ends - middle, 3, lambda _: app.set_sort(app.cycle("sort")))
    c.click(ends, y, 6, 3, lambda _: app.reverse_sort())

    c.put(x + 3, y + 1, "❯", f"{tone} accent bold")
    right = middle - 2
    if app.query:
        found = str(len(app.shown))
        right -= len(found)
        c.put(right, y + 1, found, f"{tone} muted")
        right -= 1
    count = len(app.tracks)
    hint = f"search {count} recording{'' if count == 1 else 's'}"
    field(c, x + 5, y + 1, right - x - 5, app.query, hint, app.typing, tone)


def rows(app, c, x, y, w, h, step, tracks, top, chosen, click):
    """One line per track. The playing one fills up while it plays."""
    seen = tracks[top : top + h]
    gap = MARK if step == 2 else 0
    numbered = any(t.num for t in seen)
    dated = w >= 84 or (w >= 50 and app.screen == "library" and app.cfg["sort"] == "date")
    folder = min(24, max((text_width(t.sub) for t in seen), default=0)) if w >= 64 else 0
    for i, track in enumerate(seen, top):
        row = y + (i - top) * step
        current = bool(app.now and app.now.path == track.path)
        tone = "main" if current else "high" if i == chosen else "card"
        if current:
            c.surface(x, row, w, 1, "main", PILL, gap)
            c.surface(x, row, w, 1, "deep", PILL, gap, played(app))
            if i == chosen:
                c.put(x + 1, row, "›", "main accent bold")
        elif i == chosen:
            c.surface(x, row, w, 1, "high", PILL, gap)
        past = app.screen == "queue" and app.now and i < app.pos and i != chosen
        style = f"{tone} bold" if current else f"{tone} dim" if past else tone
        faint = f"{tone} accent" if current else f"{tone} dim" if past else f"{tone} muted"
        left, right = x + 2, x + w - 2
        if numbered:
            c.put(left, row, track.num, faint)
            left += 5
        length = clock(track.length)
        c.put(right - len(length), row, length, faint)
        right -= 9
        if dated:
            c.put(right - 10, row, track.date, faint)
            right -= 13
        if folder:
            at = min(right - folder, x + w * 45 // 100)
            c.put(at, row, track.sub, faint, folder)
            right = at - 2
        c.put(left, row, track.title, style, right - left)
        c.click(x, row, w, step, lambda _, i=i: click(i))


def empty_note(app):
    if app.busy:
        return ""
    if app.tracks:
        return "Nothing matches. Press esc to clear the search."
    if app.missing:
        return "Folder not found: " + ", ".join(app.missing)
    return "No audio files found. Press f to change the folders."


# ---------------------------------------------------------------- first launch


def setup(app, c, w, h):
    """A poster with the question, the prompt, the folders and the way on."""
    wide = min(w, 80)
    head = 7 if h >= 24 else 4
    room = h - head - 6
    step = 2 if room >= 9 else 1
    listed = min(room, max(2, len(app.folders)) * step + 3 - step)
    x, y = (w - wide) // 2, (h - head - 6 - listed) // 2
    w = wide

    c.surface(x, y, w, head, "main")
    if c.images and head >= 7:
        c.shapes.append(("star", x, y, w, head, "deep"))
    if c.big and head >= 7:
        c.large(x + 3, y + 2, "Your recordings", "main bold", 2)
        c.put(x + 3, y + 4, "Where are they? Subfolders are included.", "main muted")
    else:
        c.put(x + 3, y + 1, "Your recordings", "main bold")
        c.put(x + 3, y + 2, "Where are they? Subfolders are included.", "main muted")
    y += head

    c.surface(x, y, w - 11, 3, "high", (PILL, INNER))
    c.put(x + 3, y + 1, "❯", "high accent bold")
    field(c, x + 5, y + 1, w - 11 - 7, app.path, "~/path/to/folder", True, "high")
    c.surface(x + w - 11, y, 11, 3, "third", (INNER, PILL))
    c.put(x + w - 7, y + 1, "add", "third bold")
    c.click(x + w - 11, y, 11, 3, lambda _: app.add_folder())
    y += 3

    c.surface(x, y, w, listed, "card")
    shown = (listed - 3 + step) // step
    top = scroll(app.folder_sel, 0, shown, len(app.folders))
    if not app.folders:
        c.put(x + 3, y + 1, "No folders yet.", "card muted")
    for i, (path, info) in enumerate(app.folders[top : top + shown], top):
        row = y + 1 + (i - top) * step
        tone = "high" if i == app.folder_sel else "card"
        if tone == "high":
            c.surface(x + 1, row, w - 2, 1, "high", PILL, MARK if step == 2 else 0)
        at = x + w - 7 - len(info)
        c.put(x + 3, row, path, tone, at - x - 5)
        c.put(at, row, info, f"{tone} muted")
        c.put(x + w - 5, row, CLOSE, f"{tone} accent", click=lambda _, i=i: app.remove_folder(i))
    y += listed

    tone = "solid" if app.folders else "card"
    c.surface(x, y, w, 3, tone, PILL)
    text = clip(app.note or "continue", w - 6)
    c.put(x + (w - text_width(text)) // 2, y + 1, text, f"{tone} bold" if app.folders or app.note else f"{tone} muted")
    c.click(x, y, w, 3, lambda _: app.finish_setup())
