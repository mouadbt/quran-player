"""What the app knows and what every key does. Drawing lives in ui.py."""

import os
import random

from . import config, covers, library
from .library import arrange
from .task import Task

SEEK = 10  # seconds


def move_to(value, size):
    return max(0, min(size - 1, value))


class App:
    def __init__(self, cfg, player, background):
        """background(work, done) runs work() in a thread, then done(result) here."""
        self.cfg = cfg
        self.player = player
        self.background = background
        self.running = True
        self.screen = "library"
        self.tasks = []  # running work the user has to wait for

        self.tracks = []
        self.lengths = config.read_json(config.lengths_file())
        self.missing = []  # folders that could not be opened

        # Library: the filtered list, the cursor in it, the first visible row.
        self.shown = []
        self.sel = self.top = 0
        self.query = ""
        self.typing = False

        # Queue
        self.queue = []
        self.places = {}  # path -> position in the queue
        self.pos = None  # position of the playing track
        self.queue_sel = self.queue_top = 0
        self.levels = []
        self.bars_note = ""
        self.images = False  # whether the terminal can show pictures
        self.big = False  # the same for big letters
        self.help = False  # whether the list of keys is open
        self.alone = False  # whether the player hides the list
        self.cover = None
        self.cover_loading = False

        self.page = 10  # rows of the visible list, set while drawing

        # First launch
        self.folders = []  # [path, info]
        self.folder_sel = 0
        self.path = ""
        self.note = ""

        player.repeat(cfg["repeat"])
        if cfg["folders"]:
            self.scan()
        else:
            self.open_setup()

    # -------------------------------------------------------------------- busy

    @property
    def busy(self):
        """The Task everything has to wait for, if any."""
        return self.tasks[0] if self.tasks else self.player.loading

    def run(self, label, work, done):
        """Run work(task) in the background; the app is blocked until done(result)."""
        task = Task(label)
        self.tasks.append(task)

        def finish(result):
            self.tasks.remove(task)
            done(result)

        self.background(lambda: work(task), finish)

    # ----------------------------------------------------------------- library

    def scan(self):
        folders = self.cfg["folders"]

        def work(_):
            return library.scan(folders), [f for f in folders if not os.path.isdir(os.path.expanduser(f))]

        self.run("Scanning your folders", work, self.scanned)

    def scanned(self, result):
        self.tracks, self.missing = result
        self.refresh()
        self.run(
            "Reading file lengths",
            lambda task: library.measure(self.tracks, self.lengths, task, lambda: not self.running),
            self.measured,
        )

    def measured(self, _):
        self.refresh()
        self.save_lengths()

    def save_lengths(self):
        if self.lengths:
            config.write_json(config.lengths_file(), dict(self.lengths))

    def arranged(self):
        return arrange(self.tracks, self.cfg["sort"], self.cfg["descending"])

    def refresh(self, keep=True):
        """Apply sort and search. The cursor stays on its track, or goes to the top."""
        before = self.shown[self.sel] if keep and self.sel < len(self.shown) else None
        self.shown = library.search(self.arranged(), self.query)
        self.sel = next((i for i, t in enumerate(self.shown) if before and t.path == before.path), 0)

    def set_query(self, text):
        """Typing puts the cursor on the first match, clearing leaves it in place."""
        self.query = text
        self.refresh(keep=not text)

    def set_sort(self, sort):
        """A new sort starts in its usual direction, the same one again turns around."""
        if sort == self.cfg["sort"]:
            self.reverse_sort()
            return
        self.cfg["sort"] = sort
        self.cfg["descending"] = config.DESCENDING[sort]
        self.refresh(keep=False)

    def reverse_sort(self):
        self.cfg["descending"] = not self.cfg["descending"]
        self.refresh(keep=False)

    def play_selected(self):
        if self.shown and not self.alone:
            self.play(self.shown[self.sel])

    # ---------------------------------------------------------------- playback

    @property
    def now(self):
        return None if self.pos is None else self.queue[self.pos]

    @property
    def moving(self):
        """Whether something is playing right now."""
        return bool(self.now and not self.player.state["pause"])

    @property
    def wants_bars(self):
        """cava hears everything the speakers play, so it only runs while we play.
        Otherwise the bars would dance to other apps."""
        return self.screen != "setup" and self.cfg["view"] == "bars" and self.moving and not self.bars_note

    def _line_up(self, track):
        """Queue the whole library around one track."""
        tracks = self.arranged()
        if self.cfg["shuffle"]:
            rest = [t for t in tracks if t.path != track.path]
            random.shuffle(rest)
            tracks = [track, *rest]
        elif all(t.path != track.path for t in tracks):
            tracks.insert(0, track)  # still playing, but its folder was removed
        self.queue = tracks
        self.places = {t.path: i for i, t in enumerate(tracks)}
        self.queue_sel = self.places[track.path]
        return [t.path for t in tracks], self.queue_sel

    def play(self, track):
        self.player.play(*self._line_up(track))

    def player_changed(self):
        """Called when mpv reports anything but the clock."""
        state = self.player.state
        before, self.pos = self.pos, self.places.get(state["path"])
        if self.pos is None:
            return
        if before != self.pos and self.queue_sel == before:
            self.queue_sel = self.pos  # the cursor follows along unless it was moved away
        if state["duration"] and not self.now.length:
            self.now.length = state["duration"]

    def toggle_pause(self):
        if self.now:
            self.player.send("cycle", "pause")
        elif self.cfg["shuffle"] and self.tracks:
            self.play(random.choice(self.tracks))
        elif self.shown:
            self.play(self.shown[self.sel])

    def seek(self, seconds):
        if self.now:
            self.player.send("seek", seconds)

    def seek_to(self, fraction):
        if self.now:
            self.player.send("seek", round(fraction * 100, 2), "absolute-percent")

    def next(self):
        self.player.send("playlist-next")

    def previous(self):
        self.player.send("playlist-prev")

    def toggle_shuffle(self):
        self.cfg["shuffle"] = not self.cfg["shuffle"]
        if self.now:
            paths, index = self._line_up(self.now)
            self.pos = index
            self.player.reorder(paths, index)

    def cycle(self, option):
        choices = config.CHOICES[option]
        return choices[(choices.index(self.cfg[option]) + 1) % len(choices)]

    def next_repeat(self):
        self.cfg["repeat"] = self.cycle("repeat")
        self.player.repeat(self.cfg["repeat"])

    def set_view(self, view):
        self.cfg["view"] = view

    def toggle_list(self):
        self.alone = not self.alone

    def load_cover(self):
        """Fetch the picture of the playing file when it is about to be shown.
        The previous one stays until then, which takes a tenth of a second."""
        wanted = self.images and self.screen != "setup" and self.cfg["view"] == "cover" and self.now
        if not wanted or self.cover_loading or (self.cover and self.cover.path == self.now.path):
            return
        path = self.now.path
        self.cover_loading = True
        self.background(lambda: covers.read(path), self.cover_loaded)

    def cover_loaded(self, cover):
        self.cover_loading = False
        self.cover = cover

    # ------------------------------------------------------------ first launch

    def open_setup(self):
        self.screen = "setup"
        self.folder_sel = 0
        self.path = self.note = ""
        saved = self.cfg["folders"]
        self.folders = [[folder, ""] for folder in saved]
        if saved:
            self.run("Counting files", lambda _: [[f, count_files(f)] for f in saved], self._list_folders)

    def _list_folders(self, folders):
        self.folders = folders

    def add_folder(self):
        path = self.path.strip().strip("'\"")
        if not path:
            return
        full = os.path.abspath(os.path.expanduser(path))
        listed = [f for f, _ in self.folders]

        def work(_):
            if not os.path.isdir(full):
                return "Not a folder.", ""
            if os.path.realpath(full) in [os.path.realpath(os.path.expanduser(f)) for f in listed]:
                return "Already added.", ""
            return "", count_files(full)

        def done(result):
            self.note, files = result
            if not self.note:
                self.folders.append([path.rstrip("/") if path.startswith("~/") else full, files])
                self.folder_sel = len(self.folders) - 1
                self.path = ""

        self.run("Counting files", work, done)

    def remove_folder(self, index):
        if index < len(self.folders):
            del self.folders[index]
            self.folder_sel = max(0, min(self.folder_sel, len(self.folders) - 1))
            self.note = ""

    def complete_path(self):
        """Tab: finish the folder name as far as it is certain."""
        head, _, start = self.path.rpartition("/")
        if not head and not self.path.startswith("/"):
            if self.path in ("", "~"):
                self.path = "~/"
            return

        def work(_):
            try:
                return sorted(
                    e.name for e in os.scandir(os.path.expanduser(head + "/"))
                    if e.name.startswith(start) and e.is_dir() and (start or not e.name.startswith("."))
                )
            except OSError:
                return []

        def done(names):
            if not names:
                self.note = "No such folder."
                return
            self.path = f"{head}/{os.path.commonprefix(names)}" + ("/" if len(names) == 1 else "")
            self.note = "" if len(names) == 1 else "  ".join(names)

        self.run("Looking for folders", work, done)

    def finish_setup(self):
        if not self.folders:
            self.note = "Add a folder first."
            return
        self.cfg["folders"] = [path for path, _ in self.folders]
        config.save(self.cfg)
        self.screen = "library"
        self.scan()

    # -------------------------------------------------------------------- keys

    def key(self, key):
        if self.help:
            self.help = False
            return None
        if self.screen == "setup":
            return self._setup_key(key)
        if self.typing:
            return self._search_key(key)
        if len(key) == 1 and key not in "GO":
            key = key.lower()
        actions = {
            "q": self.quit,
            "?": self.toggle_help,
            "1": lambda: self.show("queue"),
            "2": lambda: self.show("library"),
            "f": self.open_setup,
            " ": self.toggle_pause,
            "n": self.next,
            "p": self.previous,
            "left": lambda: self.seek(-SEEK),
            "right": lambda: self.seek(SEEK),
            "r": self.next_repeat,
            "v": lambda: self.set_view(self.cycle("view")),
            "tab": self.toggle_list,
            "/": self.start_search,
            "s": self.toggle_shuffle,
            "j": lambda: self.move(1),
            "down": lambda: self.move(1),
            "k": lambda: self.move(-1),
            "up": lambda: self.move(-1),
            "pgdn": lambda: self.move(self.page),
            "pgup": lambda: self.move(-self.page),
            "g": lambda: self.move(-(10**9)),
            "home": lambda: self.move(-(10**9)),
            "G": lambda: self.move(10**9),
            "end": lambda: self.move(10**9),
        }
        if self.screen == "library":
            actions |= {
                "o": lambda: self.set_sort(self.cycle("sort")),
                "O": self.reverse_sort,
                "enter": self.play_selected,
                "esc": lambda: self.set_query(""),
            }
        else:
            actions |= {
                "enter": lambda: self.play_queued(self.queue_sel),
            }
        if key in actions:
            actions[key]()

    def quit(self):
        self.running = False

    def toggle_help(self):
        self.help = not self.help

    def show(self, screen):
        self.screen = screen
        self.alone = False

    def move(self, step):
        if self.alone:
            return
        if self.screen == "library":
            self.sel = move_to(self.sel + step, max(1, len(self.shown)))
        elif self.queue:
            self.queue_sel = move_to(self.queue_sel + step, len(self.queue))

    def wheel(self, step):
        if self.help:
            return
        if self.screen == "setup":
            self.folder_sel = move_to(self.folder_sel + step, max(1, len(self.folders)))
        else:
            self.move(step * 3)

    def play_queued(self, index):
        if self.queue and not self.alone:
            self.queue_sel = index
            self.player.send("playlist-play-index", index)
            self.player.send("set_property", "pause", False)

    def click_track(self, index):
        """First click selects, a click on the selected row plays it."""
        if self.sel == index:
            self.play_selected()
        self.sel = index

    def start_search(self):
        self.show("library")
        self.typing = True

    def _search_key(self, key):
        if key == "esc":
            self.typing = False
            self.set_query("")
        elif key == "enter":
            self.typing = False
            self.play_selected()
        elif key == "tab":
            self.typing = False
        elif key in ("up", "down"):
            self.move(1 if key == "down" else -1)
        else:
            text = edit(self.query, key)
            if text != self.query:
                self.set_query(text)

    def _setup_key(self, key):
        if key == "esc":
            if self.cfg["folders"]:
                self.screen = "library"
            else:
                self.quit()
        elif key == "enter":
            self.add_folder() if self.path.strip() else self.finish_setup()
        elif key == "tab":
            self.complete_path()
        elif key == "del":
            self.remove_folder(self.folder_sel)
        elif key in ("up", "down"):
            self.folder_sel = move_to(self.folder_sel + (1 if key == "down" else -1), max(1, len(self.folders)))
        else:
            text = edit(self.path, key)
            if text != self.path:
                self.path, self.note = text, ""


def count_files(folder):
    if not os.path.isdir(os.path.expanduser(folder)):
        return "not found"
    files = library.count(folder)
    return f"{files} file{'' if files == 1 else 's'}"


def edit(text, key):
    """A one line text field without a movable cursor."""
    if key == "backspace":
        return text[:-1]
    if key == "ctrl+u":
        return ""
    if key == "ctrl+w":
        cut = text.rstrip(" /")
        return cut[: max(cut.rfind(" "), cut.rfind("/")) + 1]
    return text + key if len(key) == 1 else text
