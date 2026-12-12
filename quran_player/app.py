"""What the app knows and what every key does. Drawing lives in ui.py."""

import os
import random

from . import config, library
from .library import arrange

SEEK = 10  # seconds
VOLUME = 5  # percent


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

        self.tracks = []
        self.lengths = config.read_json(config.lengths_file())
        self.scanning = 0
        self.missing = []  # folders that could not be opened

        # Library: the filtered list, the cursor in it, the first visible row.
        self.shown = []
        self.sel = self.top = 0
        self.query = ""
        self.typing = False

        # Now Playing
        self.queue = []
        self.places = {}  # path -> position in the queue
        self.pos = None  # position of the playing track
        self.queue_sel = self.queue_top = 0
        self.queue_visible = True  # set while drawing: narrow windows have no room
        self.levels = []
        self.bars_note = ""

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

    # ----------------------------------------------------------------- library

    def scan(self):
        folders = list(self.cfg["folders"])
        self.scanning += 1

        def work():
            missing = [f for f in folders if not os.path.isdir(os.path.expanduser(f))]
            return folders, library.scan(folders), missing

        self.background(work, self.scanned)

    def scanned(self, result):
        folders, tracks, missing = result
        self.scanning -= 1
        if folders != self.cfg["folders"]:
            return  # the folders changed meanwhile, a newer scan is coming
        self.tracks, self.missing = tracks, missing
        self.refresh()
        stopped = lambda: not self.running or self.tracks is not tracks
        changed = lambda: self.background(None, self.length_found)
        self.background(lambda: library.measure(tracks, self.lengths, changed, stopped), self.save_lengths)

    def length_found(self, _):
        if self.cfg["sort"] == "length":
            self.refresh()

    def save_lengths(self, _=None):
        if self.lengths:
            config.write_json(config.lengths_file(), dict(self.lengths))

    def refresh(self, keep=True):
        """Apply sort and search. The cursor stays on its track when it can."""
        before = self.shown[self.sel] if keep and self.sel < len(self.shown) else None
        self.shown = library.search(arrange(self.tracks, self.cfg["sort"]), self.query)
        self.sel = next((i for i, t in enumerate(self.shown) if before and t.path == before.path), 0)

    def set_query(self, text):
        """Typing puts the cursor on the first match, clearing leaves it in place."""
        self.query = text
        self.refresh(keep=not text)

    def set_sort(self, sort):
        self.cfg["sort"] = sort
        self.refresh()

    def play_selected(self):
        if self.shown:
            self.play(self.shown[self.sel])

    # ---------------------------------------------------------------- playback

    @property
    def now(self):
        return None if self.pos is None else self.queue[self.pos]

    def _line_up(self, track):
        """Queue the whole library around one track."""
        tracks = arrange(self.tracks, self.cfg["sort"])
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
        if state["volume"] is not None:
            self.cfg["volume"] = round(state["volume"])

    def toggle_pause(self):
        if self.now:
            self.player.send("cycle", "pause")
        elif self.cfg["shuffle"] and self.tracks:
            self.play(random.choice(self.tracks))
        else:
            self.play_selected()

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

    def change_volume(self, step):
        self.cfg["volume"] = max(0, min(100, self.cfg["volume"] + step))
        self.player.send("set_property", "volume", self.cfg["volume"])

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

    def toggle_queue(self):
        self.cfg["queue"] = not self.cfg["queue"]

    # ------------------------------------------------------------ first launch

    def open_setup(self):
        self.screen = "setup"
        self.folders = []
        self.folder_sel = 0
        self.path = self.note = ""
        for folder in self.cfg["folders"]:
            self._list_folder(folder)

    def _list_folder(self, path):
        entry = [path, "scanning…"]
        self.folders.append(entry)

        def work():
            if not os.path.isdir(os.path.expanduser(path)):
                return "not found"
            files = library.count(path)
            return f"{files} file{'' if files == 1 else 's'}"

        self.background(work, lambda info: entry.__setitem__(1, info))

    def add_folder(self):
        path = self.path.strip().strip("'\"")
        full = os.path.abspath(os.path.expanduser(path))
        if not path:
            return
        if not os.path.isdir(full):
            self.note = "Not a folder."
        elif any(os.path.realpath(os.path.expanduser(f)) == os.path.realpath(full) for f, _ in self.folders):
            self.note = "Already added."
        else:
            self._list_folder(path.rstrip("/") if path.startswith("~/") else full)
            self.folder_sel = len(self.folders) - 1
            self.path = self.note = ""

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
        try:
            names = sorted(
                e.name for e in os.scandir(os.path.expanduser(head + "/"))
                if e.name.startswith(start) and e.is_dir() and (start or not e.name.startswith("."))
            )
        except OSError:
            names = []
        if not names:
            self.note = "No such folder."
            return
        self.path = f"{head}/{os.path.commonprefix(names)}" + ("/" if len(names) == 1 else "")
        self.note = "" if len(names) == 1 else "  ".join(names)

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
        if self.screen == "setup":
            return self._setup_key(key)
        if self.typing:
            return self._search_key(key)
        if len(key) == 1 and key != "G":
            key = key.lower()
        actions = {
            "q": self.quit,
            "1": lambda: self.show("playing"),
            "2": lambda: self.show("library"),
            "f": self.open_setup,
            " ": self.toggle_pause,
            "n": self.next,
            "p": self.previous,
            "left": lambda: self.seek(-SEEK),
            "right": lambda: self.seek(SEEK),
            "r": self.next_repeat,
            "s": self.toggle_shuffle,
            "j": lambda: self.move(1),
            "k": lambda: self.move(-1),
            "pgdn": lambda: self.move(self.page),
            "pgup": lambda: self.move(-self.page),
            "g": lambda: self.move(-(10**9)),
            "home": lambda: self.move(-(10**9)),
            "G": lambda: self.move(10**9),
            "end": lambda: self.move(10**9),
        }
        if self.screen == "library":
            actions |= {
                "/": self.start_search,
                "o": lambda: self.set_sort(self.cycle("sort")),
                "up": lambda: self.move(-1),
                "down": lambda: self.move(1),
                "enter": self.play_selected,
                "esc": lambda: self.set_query(""),
            }
        else:
            actions |= {
                "v": lambda: self.set_view(self.cycle("view")),
                "tab": self.toggle_queue,
                "up": lambda: self.change_volume(VOLUME),
                "down": lambda: self.change_volume(-VOLUME),
                "enter": lambda: self.play_queued(self.queue_sel),
            }
        if key in actions:
            actions[key]()

    def quit(self):
        self.running = False

    def show(self, screen):
        self.screen = screen

    def move(self, step):
        if self.screen == "library":
            self.sel = move_to(self.sel + step, max(1, len(self.shown)))
        elif self.queue and self.queue_visible:
            self.queue_sel = move_to(self.queue_sel + step, len(self.queue))

    def wheel(self, step):
        if self.screen == "setup":
            self.folder_sel = move_to(self.folder_sel + step, max(1, len(self.folders)))
        else:
            self.move(step * 3)

    def play_queued(self, index):
        if self.queue and self.queue_visible:
            self.queue_sel = index
            self.player.send("playlist-play-index", index)
            self.player.send("set_property", "pause", False)

    def click_track(self, index):
        """First click selects, a click on the selected row plays it."""
        if self.sel == index:
            self.play_selected()
        self.sel = index

    def start_search(self):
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
