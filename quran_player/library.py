"""Finds audio files and reads what the library shows about them.

Music folders are only ever read, never written to.
"""

import os
import re
import subprocess
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

AUDIO = {".mp3", ".m4a", ".m4b", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma"}

SURAHS = """
Al-Fatihah Al-Baqarah Aal-Imran An-Nisa Al-Maidah Al-Anam Al-Araf Al-Anfal At-Tawbah Yunus
Hud Yusuf Ar-Rad Ibrahim Al-Hijr An-Nahl Al-Isra Al-Kahf Maryam Ta-Ha
Al-Anbiya Al-Hajj Al-Muminun An-Nur Al-Furqan Ash-Shuara An-Naml Al-Qasas Al-Ankabut Ar-Rum
Luqman As-Sajdah Al-Ahzab Saba Fatir Ya-Sin As-Saffat Sad Az-Zumar Ghafir
Fussilat Ash-Shura Az-Zukhruf Ad-Dukhan Al-Jathiyah Al-Ahqaf Muhammad Al-Fath Al-Hujurat Qaf
Adh-Dhariyat At-Tur An-Najm Al-Qamar Ar-Rahman Al-Waqiah Al-Hadid Al-Mujadila Al-Hashr Al-Mumtahanah
As-Saff Al-Jumuah Al-Munafiqun At-Taghabun At-Talaq At-Tahrim Al-Mulk Al-Qalam Al-Haqqah Al-Maarij
Nuh Al-Jinn Al-Muzzammil Al-Muddaththir Al-Qiyamah Al-Insan Al-Mursalat An-Naba An-Naziat Abasa
At-Takwir Al-Infitar Al-Mutaffifin Al-Inshiqaq Al-Buruj At-Tariq Al-Ala Al-Ghashiyah Al-Fajr Al-Balad
Ash-Shams Al-Layl Ad-Duha Ash-Sharh At-Tin Al-Alaq Al-Qadr Al-Bayyinah Az-Zalzalah Al-Adiyat
Al-Qariah At-Takathur Al-Asr Al-Humazah Al-Fil Quraysh Al-Maun Al-Kawthar Al-Kafirun An-Nasr
Al-Masad Al-Ikhlas Al-Falaq An-Nas
""".split()


@dataclass(eq=False)
class Track:
    path: str
    file: str  # file name
    sub: str  # subfolder inside the chosen folder, "" at its top
    num: str  # "018", or "" when the name has no number
    title: str
    created: int = 0
    mtime: int = 0
    size: int = 0
    length: float | None = None
    folder: int = 0  # which of the chosen folders, in their order

    def __post_init__(self):
        self.search = normalize(f"{self.num} {self.title} {self.file} {self.sub}")
        self.order = self.folder, natural(self.sub), natural(self.file)
        self.date = time.strftime("%Y-%m-%d", time.localtime(self.created))

    @property
    def label(self):
        return f"{self.num} {self.title}".strip()


def normalize(text):
    """Letters and digits only, without accents or tashkeel."""
    return "".join(c for c in unicodedata.normalize("NFKD", text).lower() if c.isalnum())


def natural(text):
    """Sort key that puts 2 before 10."""
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p) for p in re.split(r"(\d+)", text.lower()) if p]


def describe(stem):
    """File name without extension -> (number, readable title)."""
    if re.fullmatch(r"[0-9]{3}", stem) and 1 <= int(stem) <= 114:
        return stem, SURAHS[int(stem) - 1]
    match = re.fullmatch(r"\s*([0-9]{1,3})[\s._-]+(.*\w.*)", stem)
    num, rest = (match[1].zfill(3), match[2]) if match else ("", stem)
    title = " ".join(rest.replace("_", " ").split())
    if title == title.lower():
        title = re.sub(r"(^|[\s-])(\w)", lambda m: m[1] + m[2].upper(), title)
    return num, title or stem


def find(folder):
    """Every audio file under a folder."""
    for base, dirs, files in os.walk(os.path.expanduser(folder)):
        dirs.sort()
        for name in files:
            if os.path.splitext(name)[1].lower() in AUDIO:
                yield os.path.join(base, name)


def count(folder):
    return sum(1 for _ in find(folder))


def _stat(paths):
    """path -> (created, mtime, size). Uses stat(1): Python can't read creation time on Linux."""
    found = {}
    for i in range(0, len(paths), 500):
        out = subprocess.run(
            ["stat", "--printf=%W %Y %s %n\\0", "--", *paths[i : i + 500]],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ).stdout
        for line in out.split(b"\0")[:-1]:
            born, mtime, size, name = line.split(b" ", 3)
            found[os.fsdecode(name)] = (int(born) or int(mtime), int(mtime), int(size))
    return found


def scan(folders):
    """All tracks of all folders. A file reachable from two folders is listed once."""
    places = {}
    for number, folder in enumerate(folders):
        root = os.path.expanduser(folder)
        for path in find(root):
            places.setdefault(os.path.realpath(path), (path, root, number))
    stats = _stat([path for path, _, _ in places.values()])
    tracks = []
    for path, root, number in places.values():
        if path not in stats:
            continue
        file = os.path.basename(path)
        sub = os.path.relpath(os.path.dirname(path), root)
        num, title = describe(os.path.splitext(file)[0])
        tracks.append(Track(path, file, "" if sub == "." else sub, num, title, *stats[path], folder=number))
    return tracks


def arrange(tracks, sort, descending):
    """Sorted copy. Equal dates and lengths are in name order; unknown lengths come last."""
    if sort == "name":
        return sorted(tracks, key=lambda t: t.order, reverse=descending)
    tracks = sorted(tracks, key=lambda t: t.order)
    if sort == "date":
        return sorted(tracks, key=lambda t: t.created, reverse=descending)
    unknown = [t for t in tracks if t.length is None]
    return sorted((t for t in tracks if t.length is not None), key=lambda t: t.length, reverse=descending) + unknown


def search(tracks, query):
    words = [w for w in map(normalize, query.split()) if w]
    return [t for t in tracks if all(w in t.search for w in words)]


def _probe(path):
    """Length in seconds, 0 for a file without one, None when there was no answer."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "file:" + path],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
        ).stdout
        return float(out)
    except ValueError:
        return 0.0 if os.path.exists(path) else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def measure(tracks, cache, task, stopped):
    """Fill in track lengths, from the cache when the file has not changed."""
    missing = []
    for track in tracks:
        saved = cache.get(track.path)
        if isinstance(saved, list) and len(saved) == 3 and saved[:2] == [track.mtime, track.size]:
            track.length = saved[2] or None
        else:
            missing.append(track)
    task.total = len(missing)

    def work(track):
        if stopped():
            return
        length = _probe(track.path)
        if length is not None:
            track.length = length or None
            cache[track.path] = [track.mtime, track.size, length]
        task.finished.append(track)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(work, missing))
