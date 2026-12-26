"""Run with: python3 -m unittest

Uses only temporary folders, never your saved settings or recordings.
"""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from collections import deque
from itertools import product
from pathlib import Path
from unittest import mock

from quran_player import config, covers, library, shapes, ui
from quran_player.__main__ import handle
from quran_player.app import App, edit
from quran_player.covers import Cover
from quran_player.library import Track, arrange, describe, search
from quran_player.player import Player
from quran_player.task import GRACE, Task
from quran_player.term import Canvas, Terminal, Theme, clip, parse, text_width


class FakePlayer:
    def __init__(self):
        self.state = {"path": None, "pause": False, "duration": None, "time-pos": None}
        self.loading = None
        self.sent = []

    def send(self, *command):
        self.sent.append(command)

    def play(self, paths, index):
        self.paths = paths
        self.state["path"] = paths[index]

    def reorder(self, paths, index):
        self.paths = paths
        assert paths[index] == self.state["path"]

    def repeat(self, mode):
        self.mode = mode


class Isolated(unittest.TestCase):
    """Settings, cache and home all point at a temporary folder."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="quran-player-test-"))
        self.addCleanup(shutil.rmtree, self.dir)
        env = {"HOME": self.dir, "XDG_CONFIG_HOME": self.dir / "config", "XDG_CACHE_HOME": self.dir / "cache"}
        patch = mock.patch.dict(os.environ, {k: str(v) for k, v in env.items()})
        patch.start()
        self.addCleanup(patch.stop)

    def files(self, *names):
        for name in names:
            path = self.dir / "quran" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
        return str(self.dir / "quran")


class AppTest(Isolated):
    def app(self, names=("001.mp3", "018_al-kahf.mp3", "036_ya-sin.mp3"), **settings):
        cfg = {**config.load(), "sort": "name", "descending": False, **settings}
        if names:
            cfg["folders"] = [self.files(*names)]

        def background(work, done):
            done(work())

        with mock.patch.object(library, "_probe", return_value=60.0):
            app = App(cfg, FakePlayer(), background)
        return app

    def press(self, app, *keys):
        for key in keys:
            app.key(key)
            app.player_changed()

    def test_plays_and_follows_the_queue(self):
        app = self.app()
        self.press(app, "j", "enter")
        self.assertEqual(app.now.label, "018 Al-Kahf")
        self.assertEqual([t.num for t in app.queue], ["001", "018", "036"])
        app.player.state["path"] = app.queue[2].path
        app.player_changed()
        self.assertEqual((app.pos, app.queue_sel), (2, 2))

    def test_cursor_stays_when_moved_away(self):
        app = self.app()
        self.press(app, "enter", "1", "j", "j")
        app.player.state["path"] = app.queue[1].path
        app.player_changed()
        self.assertEqual((app.pos, app.queue_sel), (1, 2))

    def test_shuffle_keeps_the_playing_track(self):
        app = self.app([f"{n:03}.mp3" for n in range(1, 60)])
        self.press(app, "j", "j", "enter", "s")
        self.assertEqual((app.now.num, app.pos), ("003", 0))
        self.assertNotEqual([t.num for t in app.queue[1:]], sorted(t.num for t in app.queue[1:]))
        self.assertEqual(len(set(app.player.paths)), 59)
        self.press(app, "s")
        self.assertEqual((app.now.num, app.pos), ("003", 2))

    def test_position_is_shown_once(self):
        app = self.app([f"{n:04} file.mp3" for n in range(1, 1638)])
        self.press(app, "enter", "1")
        for size in ((60, 30), (142, 38)):
            self.assertEqual(ui.draw(app, *size).text().count("1 of 1637 "), 1)

    def test_player_alone(self):
        app = self.app()
        self.press(app, "enter", "tab")
        text = ui.draw(app, 142, 38).text()
        self.assertIn("Al-Fatihah", text)
        self.assertNotIn("Ya-Sin", text)
        self.press(app, "j", "enter")  # nobody sees the list, so nothing happens in it
        self.assertEqual((app.sel, app.now.num), (0, "001"))
        self.press(app, "/")
        self.assertEqual((app.alone, app.screen, app.typing), (False, "library", True))
        self.press(app, "esc", "tab")
        self.assertIn("Ya-Sin", ui.draw(app, 80, 20).text())  # too small to hide it

    def test_space_starts_when_nothing_plays(self):
        app = self.app()
        self.press(app, " ")
        self.assertEqual(app.now.num, "001")
        self.press(app, " ")
        self.assertIn(("cycle", "pause"), app.player.sent)

    def test_search_takes_every_letter(self):
        app = self.app()
        self.press(app, "/", *"quls")
        self.assertTrue(app.running)
        self.assertEqual(app.shown, [])
        self.press(app, "ctrl+u", *"sin", "enter")
        self.assertEqual(app.now.num, "036")
        self.press(app, "esc")
        self.assertEqual((len(app.shown), app.shown[app.sel].num), (3, "036"))

    def test_sort_direction(self):
        app = self.app()
        nums = lambda: [t.num for t in app.shown]
        self.press(app, "G", "O")
        self.assertEqual((nums(), app.sel), (["036", "018", "001"], 0))
        self.assertIn("z to a", ui.draw(app, 142, 38).text())
        self.press(app, "o")  # on to length, in its usual direction
        self.assertEqual((app.cfg["sort"], app.cfg["descending"]), ("length", True))
        self.press(app, "o", "o")
        self.assertEqual((app.cfg["sort"], nums()), ("name", ["001", "018", "036"]))
        app.set_sort("name")  # what a click on the active button does
        self.assertEqual(nums(), ["036", "018", "001"])

    def test_waiting_blocks_everything(self):
        app = self.app()
        waiting = []
        app.background = lambda work, done: waiting.append((work, done))
        app.scan()
        events = deque([("key", "j")])
        self.assertFalse(handle(app, None, events))
        self.assertEqual(len(events), 1)  # kept: nobody has seen the indicator yet
        app.tasks[0].started -= GRACE
        app.tasks[0].total = 4
        app.tasks[0].finished.append(1)
        for screen in ("setup", "library", "queue"):
            app.screen = screen
            for size in ((60, 16), (142, 38)):
                canvas = ui.draw(app, *size)
                self.assertIn("Scanning your folders", canvas.text())
                self.assertIn("1 / 4", canvas.text())
                self.assertEqual(canvas.spots, [])
        app.screen = "library"
        events += [("key", "q"), ("click", 5, 9), ("wheel", 1)]
        handle(app, None, events)
        self.assertEqual((len(events), app.sel, app.running), (0, 0, True))
        while waiting:
            work, done = waiting.pop(0)
            done(work())
        self.assertIsNone(app.busy)
        handle(app, None, deque([("key", "j")]))
        self.assertEqual(app.sel, 1)

    def test_cover(self):
        app = self.app()
        self.press(app, "enter", "1")
        wide, none = Cover(app.now.path, b"png", 1600, 800), Cover(app.now.path)
        with mock.patch.object(covers, "read", return_value=wide) as read:
            app.load_cover()
            read.assert_not_called()  # this terminal shows no pictures
            app.images = True
            app.load_cover()
            app.load_cover()
            read.assert_called_once()
        kinds = lambda: [shape[0] for shape in ui.draw(app, 142, 38).shapes]
        self.assertIn("cover", kinds())
        app.cover = none
        self.assertIn("star", kinds())
        self.assertNotIn("cover", kinds())
        app.images = False
        self.assertEqual(kinds(), [])

    def test_shapes_fit_every_font(self):
        app = self.app()
        self.press(app, "enter")
        app.images = app.big = True
        app.levels = [i / 22 for i in range(22)]
        with mock.patch("sys.stdin"), mock.patch("sys.stdout"):
            terminal = Terminal()
        made = set()
        for terminal.pixels in ((5, 11), (8, 17), (9, 20), (13, 27)):
            for w, h, view, paused in product((60, 77, 101, 122, 145, 209), (17, 29, 44, 71), ("cover", "bars"), (0, 1)):
                app.cfg["view"], app.player.state["pause"] = view, paused
                for screen in ("setup", "library"):
                    app.screen = screen
                    for shape in ui.draw(app, w, h).shapes:
                        for (_, kind, *details), _, _, _, _ in terminal._parts(*shape):
                            key = kind, *details
                            if key in made or kind == "wave":
                                continue
                            made.add(key)
                            if kind == "box" or len(made) % 5 == 0:  # the big ones take long
                                width, height, alpha = getattr(shapes, kind)(*details)
                                self.assertEqual(len(alpha), width * height, key)
        self.assertGreater(len(made), 100)

    def test_first_launch(self):
        folder = self.files("a/001.mp3", "b/002.mp3")
        app = self.app(names=())
        self.assertEqual(app.screen, "setup")
        self.press(app, "enter")
        self.assertEqual(app.note, "Add a folder first.")
        self.press(app, *"~/qu", "tab")
        self.assertEqual(app.path, "~/quran/")
        with mock.patch.object(library, "_probe", return_value=60.0):
            self.press(app, "enter", *folder, "enter")
            self.assertEqual(app.note, "Already added.")
            self.assertEqual(app.folders, [["~/quran", "2 files"]])
            self.press(app, "ctrl+u", "enter")
        self.assertEqual(app.screen, "library")
        self.assertEqual([t.sub for t in app.shown], ["a", "b"])
        self.assertEqual(config.load()["folders"], ["~/quran"])

    def test_setup_removes_and_cancels(self):
        app = self.app()
        self.press(app, "f", "del")
        self.assertEqual(app.folders, [])
        self.press(app, "esc")
        self.assertEqual((app.screen, len(app.cfg["folders"])), ("library", 1))

    def test_missing_folder_is_named(self):
        app = self.app()
        app.cfg["folders"] = ["/nowhere/quran"]
        app.scan()
        self.assertIn("Folder not found: /nowhere/quran", ui.draw(app, 120, 30).text())

    def test_every_screen_fits_every_size(self):
        long = "012 " + "سورة يوسف " * 11 + "漢字.mp3"
        for names in ((), (long,), [f"{n:03}.mp3" for n in range(1, 115)]):
            app = self.app(names)
            self.press(app, "enter")
            for screen, view, able in product(("setup", "library", "queue"), config.CHOICES["view"], (False, True)):
                app.screen, app.cfg["view"] = screen, view
                app.images = app.big = able
                app.alone = able and view == "bars"
                for w, h in product((20, 50, 60, 63, 76, 90, 142, 240), (5, 16, 22, 24, 38, 70)):
                    canvas = ui.draw(app, w, h)
                    for line in canvas.text().split("\n"):
                        self.assertEqual(text_width(line), w, (screen, view, w, h, line))
                    for kind, x, y, columns, rows, *_ in canvas.shapes:
                        inside = x >= 0 and y >= 0 and columns > 0 and x + columns <= w and y + rows <= h
                        self.assertTrue(inside, (screen, view, w, h, kind, x, y, columns, rows))

    def test_help(self):
        app = self.app()
        app.key("?")
        for w, h in ((60, 16), (142, 38)):
            text = ui.draw(app, w, h).text()
            for _, what in ui.HELP:
                self.assertIn(what, text)
        app.key("q")  # any key only closes it
        self.assertEqual((app.help, app.running), (False, True))

    def test_clicks(self):
        app = self.app()
        app.key("enter")
        app.player_changed()

        def click(label):
            canvas = ui.draw(app, 142, 38)
            y, line = next((y, l) for y, l in enumerate(canvas.text().split("\n")) if label in l)
            canvas.hit(line.index(label), y)()

        click("1 queue")
        self.assertEqual(app.screen, "queue")
        click("v cover")
        self.assertEqual(app.cfg["view"], "bars")
        click("036")
        self.assertIn(("playlist-play-index", 2), app.player.sent)
        click("r repeat")
        self.assertEqual(app.player.mode, "all")

    def test_bars_only_listen_while_playing(self):
        app = self.app(view="bars")
        app.key("enter")
        app.show("queue")
        self.assertFalse(app.wants_bars)  # nothing is playing yet
        app.player_changed()
        self.assertTrue(app.wants_bars)
        app.player.state["pause"] = True
        self.assertFalse(app.wants_bars)


class LibraryTest(Isolated):
    def test_names(self):
        self.assertEqual(len(library.SURAHS), 114)
        for stem, expected in {
            "018_al-kahf": ("018", "Al-Kahf"),
            "018": ("018", "Al-Kahf"),
            "115": ("", "115"),
            "2 - Al Baqarah": ("002", "Al Baqarah"),
            "surah yasin": ("", "Surah Yasin"),
            "سورة الكهف": ("", "سورة الكهف"),
            "2024 Ramadan": ("", "2024 Ramadan"),
        }.items():
            self.assertEqual(describe(stem), expected, stem)

    def test_scan(self):
        folder = self.files("b/10.mp3", "b/2.MP3", "a.ogg", "cover.jpg", "odd\nname.mp3")
        tracks = library.scan([folder, folder + "/b", "/nowhere"])
        names = lambda tracks: [t.file for t in arrange(tracks, "name", False)]
        self.assertEqual(names(tracks), ["a.ogg", "odd\nname.mp3", "2.MP3", "10.mp3"])
        self.assertEqual(names(library.scan([folder + "/b", folder])), ["2.MP3", "10.mp3", "a.ogg", "odd\nname.mp3"])
        self.assertTrue(all(abs(t.created - time.time()) < 60 for t in tracks))

    def test_sort_and_search(self):
        track = lambda title, created, length: Track(title, title + ".mp3", "", "", title, created, length=length)
        tracks = [track("Hud", 1, 30), track("Al-Kahf", 3, None), track("الكَهْف", 2, 90)]
        order = lambda sort, descending: [t.title for t in arrange(tracks, sort, descending)]
        self.assertEqual(order("date", True), ["Al-Kahf", "الكَهْف", "Hud"])
        self.assertEqual(order("date", False), ["Hud", "الكَهْف", "Al-Kahf"])
        self.assertEqual(order("length", True), ["الكَهْف", "Hud", "Al-Kahf"])
        self.assertEqual(order("length", False), ["Hud", "الكَهْف", "Al-Kahf"])  # unknown stays last
        self.assertEqual([t.title for t in search(tracks, "alk")], ["Al-Kahf"])
        self.assertEqual([t.title for t in search(tracks, "الكهف")], ["الكَهْف"])

    def test_lengths_are_cached(self):
        track = Track("/x.mp3", "x.mp3", "", "", "X", mtime=5, size=9)
        cache = {"/x.mp3": [5, 9, 12.5]}

        def measure(probe):
            task = Task("")
            with mock.patch.object(library, "_probe", side_effect=probe):
                library.measure([track], cache, task, lambda: False)
            return task.total, len(task.finished), track.length

        self.assertEqual(measure([]), (0, 0, 12.5))
        track.size = 10
        self.assertEqual(measure([20.0]), (1, 1, 20.0))
        self.assertEqual(cache["/x.mp3"], [5, 10, 20.0])
        track.size = 11
        self.assertEqual(measure([0.0]), (1, 1, None))  # not audio: remembered
        self.assertEqual(measure([]), (0, 0, None))
        track.size = 12
        self.assertEqual(measure([None]), (1, 1, None))  # no answer: asked again next time
        self.assertEqual(measure([7.0]), (1, 1, 7.0))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_covers(self):
        make = lambda *args: subprocess.run(["ffmpeg", "-v", "error", *args], check=True, cwd=self.dir)
        make("-f", "lavfi", "-i", "color=red:s=320x180", "-frames:v", "1", "art.png")
        make("-f", "lavfi", "-i", "color=blue:s=3000x3000", "-frames:v", "1", "big.png")
        make("-f", "lavfi", "-i", "anullsrc=d=1", "plain.mp3")
        make("-i", "plain.mp3", "-i", "art.png", "-map", "0", "-map", "1", "-c", "copy", "art.mp3")
        size = lambda name: (lambda c: (c.width, c.height, bool(c.png)))(covers.read(str(self.dir / name)))
        self.assertEqual(size("art.mp3"), (320, 180, True))
        self.assertEqual(size("plain.mp3"), (0, 0, False))
        (self.dir / "big.png").rename(self.dir / "Cover.PNG")
        self.assertEqual(size("plain.mp3"), (512, 512, True))
        self.assertEqual(size("art.mp3"), (320, 180, True))


class ConfigTest(Isolated):
    def test_bad_values_fall_back(self):
        config.write_json(config.config_file(), {
            "folder": "/old", "folders": ["~/a", 3], "sort": "nope", "volume": 80, "shuffle": "yes", "view": "bars",
        })
        self.assertEqual(config.load(), dict(config.DEFAULTS, folders=["~/a"], view="bars"))

    def test_settings_from_before_directions(self):
        config.write_json(config.config_file(), {"sort": "name"})
        self.assertFalse(config.load()["descending"])

    def test_broken_file(self):
        config.config_file().parent.mkdir(parents=True)
        config.config_file().write_text("{")
        self.assertEqual(config.load(), config.DEFAULTS)


class TermTest(unittest.TestCase):
    def test_parse(self):
        data = b"q\033[A\033[<0;5;7M\033[<65;1;1M\r\033]11;rgb:0404/0909/0c0c\033\\" + "ك".encode() + b"\033"
        self.assertEqual(parse(data), ([
            ("key", "q"), ("key", "up"), ("click", 4, 6), ("wheel", 1), ("key", "enter"),
            ("color", "bg", (4, 9, 12)), ("key", "ك"),
        ], b"\033"))

    def test_parse_waits_for_the_rest(self):
        whole = b"\033]4;4;rgb:9b9b/8b8b/6d6d\033\\\033_Gi=7114;OK\033\\\033_Gi=7114;EBAD:no\033\\\033]4;5;rgb:00/00/ff\033\\\033[1;3R\033[1;1R\033[5~" + "ك".encode()
        events = [("color", "accent", (155, 139, 109)), ("images",), ("color", "second", (0, 0, 255)), ("big",), ("key", "pgup"), ("key", "ك")]
        for cut in range(len(whole)):
            first, rest = parse(whole[:cut])
            second, _ = parse(rest + whole[cut:])
            self.assertEqual(first + second, events, cut)

    def test_text(self):
        self.assertEqual(clip("Al-Kahf", 4), "Al-…")
        self.assertEqual(text_width("كَهْف漢"), 5)
        canvas = Canvas(6, 1)
        canvas.put(0, 0, "漢字漢字")
        self.assertEqual(text_width(canvas.text()), 6)

    def test_theme_mixes_once_colours_are_known(self):
        theme = Theme()
        self.assertEqual(theme.sgr("high accent"), "\033[0;7;34m")
        for name, rgb in {"fg": (200,) * 3, "bg": (0,) * 3, "accent": (100,) * 3, "second": (50,) * 3}.items():
            self.assertTrue(theme.learn(name, rgb))
        self.assertFalse(theme.learn("bg", (0, 0, 0)))
        self.assertEqual(theme.sgr("main accent"), "\033[0;48;2;27;27;27;38;2;100;100;100m")

    def test_shapes(self):
        def rows(shape):
            width, height, alpha = shape
            self.assertEqual(len(alpha), width * height)
            return [alpha[i : i + width] for i in range(0, len(alpha), width)]

        box = rows(shapes.box(50, 30, 15, 4))
        self.assertEqual(box, box[::-1])
        self.assertEqual((box[0][0], box[0][25], box[15][2], box[3][45]), (0, 255, 255, 255))
        self.assertEqual(len(rows(shapes.foot(12, 6))), 6)
        for size in ((300, 200), (200, 300), (700, 120)):
            star = rows(shapes.star(*size, 26))
            self.assertFalse(any(star[0]) or any(row[-1] for row in star))
            self.assertTrue(any(map(any, star)))
            shade = rows(shapes.shade(*size, 26))
            self.assertLess(shade[size[1] // 3][100], shade[-30][100])
        self.assertEqual(len(shapes.wave(333, 20, 3, 4)[2]), 333 * 20)

    def test_paint(self):
        """Only what changed is written, and big letters are wiped as a whole."""
        terminal = Terminal.__new__(Terminal)
        with mock.patch("sys.stdin"), mock.patch("sys.stdout"):
            terminal.__init__()
        written = []
        terminal.write = written.append
        terminal.pixels = 10, 20
        for name, rgb in {"fg": (200,) * 3, "bg": (0,) * 3, "accent": (100,) * 3, "second": (50,) * 3}.items():
            terminal.theme.learn(name, rgb)

        def paint(title, fraction):
            written.clear()
            canvas = Canvas(40, 8, True, True)
            canvas.surface(0, 0, 40, 8, "main")
            canvas.large(4, 2, title, "main", 2)
            canvas.shapes.append(("wave", 4, 5, 30, 1, fraction, True))
            terminal.paint(canvas)
            return "".join(written)

        self.assertIn("a=t", paint("Hud", 0.5))
        self.assertEqual(paint("Hud", 0.5), "")
        terminal.shown_size = None  # what a resize does, even one back to the same size
        self.assertIn("a=t", paint("Hud", 0.5))
        moved = paint("Hud", 0.6)
        self.assertNotIn("a=t", moved)  # the same pictures at another place
        self.assertNotIn("Hud", moved)
        renamed = paint("Nuh", 0.6)
        self.assertEqual(renamed.count("\033[2K"), 2)
        self.assertNotIn("a=p", renamed)

        art = Cover("/x", b"")
        terminal._place([("cover", 0, 0, 9, 6, "", art)])
        out = "".join(terminal._place([]))  # covers are big, so they are not kept
        self.assertIn("d=I", out)
        self.assertFalse([key for key in terminal.sent if key[1] == "cover"])

    def test_edit(self):
        self.assertEqual(edit("~/a/b/", "ctrl+w"), "~/a/")
        self.assertEqual(edit("ab", "backspace"), "a")
        self.assertEqual(edit("ab", "pgup"), "ab")


@unittest.skipUnless(shutil.which("mpv") and shutil.which("ffmpeg"), "needs mpv and ffmpeg")
class PlayerTest(Isolated):
    def setUp(self):
        super().setUp()
        self.paths = []
        for i, seconds in enumerate((30, 30, 1)):
            path = self.dir / f"{i}.ogg"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"anullsrc=r=8000:cl=mono:d={seconds}", str(path)],
                check=True,
            )
            self.paths.append(str(path))
        self.player = Player(extra=["--ao=null"])
        self.addCleanup(self.player.close)

    def wait(self, **expected):
        expected = {k.replace("_", "-"): v for k, v in expected.items()}
        deadline = time.monotonic() + 5
        self.player.socket.settimeout(5)
        while any(self.player.state[k] != v for k, v in expected.items()):
            self.assertLess(time.monotonic(), deadline, (expected, self.player.state))
            self.player.pump()

    def test_queue(self):
        a, b, short = self.paths
        self.player.play(self.paths, 1)
        self.wait(path=b, pause=False)
        self.player.reorder([b, short, a], 0)
        self.player.send("playlist-next")
        self.wait(path=short)
        self.wait(path=a)  # went on by itself after one second
        self.player.reorder([a, b, short], 0)
        self.player.send("playlist-next")
        self.wait(path=b)
        self.player.reorder(self.paths, 1)
        self.player.send("playlist-prev")
        self.wait(path=a)

    def test_repeat_and_end(self):
        a, b, short = self.paths
        self.player.repeat("all")
        self.player.play([a, short], 1)
        self.wait(path=short)
        self.wait(path=a)
        self.player.repeat("off")
        self.player.send("playlist-next")
        self.wait(path=short)
        self.wait(path=None)

    def test_opening_always_ends(self):
        def opened():
            started = False
            deadline = time.monotonic() + 5
            while not started or self.player.loading:
                self.assertLess(time.monotonic(), deadline)
                self.player.pump()
                started |= bool(self.player.loading)

        self.player.play(self.paths, 0)
        opened()
        self.player.send("set_property", "pause", True)
        self.player.send("playlist-next")  # also while paused
        opened()
        self.player.play(["/nowhere/1.mp3", "/nowhere/2.mp3"], 0)  # and when nothing can be opened
        opened()

    def test_huge_queue_does_not_hang(self):
        paths = [f"/nowhere/{i}.mp3" for i in range(8000)] + [self.paths[0]]
        self.player.play(paths, 8000)
        self.wait(path=self.paths[0])

    def test_mpv_ends_with_us(self):
        self.player.socket.close()
        self.assertEqual(self.player.process.wait(5), 0)


if __name__ == "__main__":
    unittest.main()
