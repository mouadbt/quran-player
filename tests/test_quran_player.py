"""Run with: python3 -m unittest

Uses only temporary folders, never your saved settings or recordings.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from quran_player import config, library, ui
from quran_player.app import App, edit
from quran_player.library import Track, arrange, describe, search
from quran_player.player import Player
from quran_player.term import Canvas, Theme, clip, parse, text_width


class FakePlayer:
    def __init__(self):
        self.state = {"path": None, "pause": False, "duration": None, "volume": 80, "time-pos": None}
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
        cfg = dict(config.load(), sort="name", **settings)
        if names:
            cfg["folders"] = [self.files(*names)]

        def background(work, done):
            done(work() if work else None)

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

    def test_sort_keeps_the_selected_track(self):
        app = self.app()
        self.press(app, "G", "o", "o")
        self.assertEqual(app.shown[app.sel].num, "036")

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
            for screen in ("setup", "library", "playing"):
                for view in config.CHOICES["view"]:
                    app.screen, app.cfg["view"] = screen, view
                    for w in (20, 50, 63, 76, 90, 142, 240):
                        for h in (5, 16, 22, 38, 70):
                            canvas = ui.draw(app, w, h)
                            for line in canvas.text().split("\n"):
                                self.assertEqual(text_width(line), w, (screen, view, w, h, line))

    def test_clicks(self):
        app = self.app()
        app.key("enter")
        app.player_changed()

        def click(label):
            canvas = ui.draw(app, 142, 38)
            y, line = next((y, l) for y, l in enumerate(canvas.text().split("\n")) if label in l)
            canvas.hit(line.index(label), y)()

        click("1 Now Playing")
        self.assertEqual(app.screen, "playing")
        click("bars")
        self.assertEqual(app.cfg["view"], "bars")
        click("036")
        self.assertIn(("playlist-play-index", 2), app.player.sent)
        click("repeat: off")
        self.assertEqual(app.player.mode, "all")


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
        names = lambda tracks: [t.file for t in arrange(tracks, "name")]
        self.assertEqual(names(tracks), ["a.ogg", "odd\nname.mp3", "2.MP3", "10.mp3"])
        self.assertEqual(names(library.scan([folder + "/b", folder])), ["2.MP3", "10.mp3", "a.ogg", "odd\nname.mp3"])
        self.assertTrue(all(abs(t.created - time.time()) < 60 for t in tracks))

    def test_sort_and_search(self):
        track = lambda title, created, length: Track(title, title + ".mp3", "", "", title, created, length=length)
        tracks = [track("Hud", 1, 30), track("Al-Kahf", 3, None), track("الكَهْف", 2, 90)]
        order = lambda sort: [t.title for t in arrange(tracks, sort)]
        self.assertEqual(order("date"), ["Al-Kahf", "الكَهْف", "Hud"])
        self.assertEqual(order("length"), ["الكَهْف", "Hud", "Al-Kahf"])
        self.assertEqual([t.title for t in search(tracks, "alk")], ["Al-Kahf"])
        self.assertEqual([t.title for t in search(tracks, "الكهف")], ["الكَهْف"])

    def test_lengths_are_cached(self):
        track = Track("/x.mp3", "x.mp3", "", "", "X", mtime=5, size=9)
        cache = {"/x.mp3": [5, 9, 12.5]}
        with mock.patch.object(library, "_probe", side_effect=AssertionError):
            library.measure([track], cache, lambda: None, lambda: False)
        self.assertEqual(track.length, 12.5)
        track.size = 10
        with mock.patch.object(library, "_probe", return_value=20.0):
            library.measure([track], cache, lambda: None, lambda: False)
        self.assertEqual(cache["/x.mp3"], [5, 10, 20.0])


class ConfigTest(Isolated):
    def test_bad_values_fall_back(self):
        config.write_json(config.config_file(), {
            "folder": "/old", "folders": ["~/a", 3], "sort": "nope", "volume": 900, "shuffle": "yes", "view": "bars",
        })
        self.assertEqual(config.load(), dict(config.DEFAULTS, folders=["~/a"], volume=100, view="bars"))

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
        whole = b"\033]4;2;rgb:9b9b/8b8b/6d6d\033\\\033[5~" + "ك".encode()
        for cut in range(len(whole)):
            first, rest = parse(whole[:cut])
            second, _ = parse(rest + whole[cut:])
            self.assertEqual(first + second, [("color", "accent", (155, 139, 109)), ("key", "pgup"), ("key", "ك")], cut)

    def test_text(self):
        self.assertEqual(clip("Al-Kahf", 4), "Al-…")
        self.assertEqual(text_width("كَهْف漢"), 5)
        canvas = Canvas(6, 1)
        canvas.put(0, 0, "漢字漢字")
        self.assertEqual(text_width(canvas.text()), 6)

    def test_theme_mixes_once_colours_are_known(self):
        theme = Theme()
        self.assertEqual(theme.sgr("tint accent"), "\033[0;7;32m")
        for name, rgb in {"fg": (200,) * 3, "bg": (0,) * 3, "accent": (100,) * 3}.items():
            self.assertTrue(theme.learn(name, rgb))
        self.assertFalse(theme.learn("bg", (0, 0, 0)))
        self.assertEqual(theme.sgr("tint accent"), "\033[0;48;2;16;16;16;32m")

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
        self.player = Player(50, extra=["--ao=null"])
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
        self.wait(path=b, pause=False, volume=50)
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

    def test_huge_queue_does_not_hang(self):
        paths = [f"/nowhere/{i}.mp3" for i in range(8000)] + [self.paths[0]]
        self.player.play(paths, 8000)
        self.wait(path=self.paths[0])

    def test_mpv_ends_with_us(self):
        self.player.socket.close()
        self.assertEqual(self.player.process.wait(5), 0)


if __name__ == "__main__":
    unittest.main()
