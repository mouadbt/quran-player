#!/usr/bin/env python3
"""
Minimal Terminal Quran Recitation Player
Features:
- First-run folder prompt (saved in ~/.config/quran_player/config.json)
- Scans all recitations recursively & shuffles them randomly
- Immediately starts playing on launch
- Minimal TUI showing Recitation Title, Progress, Current/End Time
- Controls: [←] Previous, [→] Next, [Space] Pause/Resume, [R] Reshuffle, [Q] Quit
"""

import os
import sys
import json
import time
import socket
import random
import curses
import subprocess
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "quran_player"
CONFIG_FILE = CONFIG_DIR / "config.json"
SOCKET_FILE = "/tmp/quran_mpv_socket.sock"

AUDIO_EXTS = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac", ".wma", ".m4b"}

def get_recitations_dir():
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                folder = Path(data.get("folder", "")).expanduser()
                if folder.exists() and folder.is_dir():
                    return folder
        except Exception:
            pass

    print("==================================================")
    print("       🕋 QURAN RECITATIONS TERMINAL PLAYER      ")
    print("==================================================")
    while True:
        path_str = input("\nEnter the folder path containing your Quran recitations: ").strip()
        path_str = path_str.strip("'\"")
        folder = Path(path_str).expanduser()
        if folder.exists() and folder.is_dir():
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump({"folder": str(folder.resolve())}, f, indent=2)
            print(f"✓ Saved folder path: {folder.resolve()}\n")
            return folder.resolve()
        else:
            print("❌ Invalid directory path. Please enter a valid folder path.")

def scan_audio_files(folder):
    files = []
    for ext in AUDIO_EXTS:
        files.extend(folder.rglob(f"*{ext}"))
        files.extend(folder.rglob(f"*{ext.upper()}"))
    files = sorted(list(set(files)))
    return files

class MPVController:
    def __init__(self, socket_path=SOCKET_FILE):
        self.socket_path = socket_path
        self.process = None

    def start(self, track_path):
        self.stop()
        if os.path.exists(self.socket_path):
            try:
                os.remove(self.socket_path)
            except OSError:
                pass

        cmd = [
            "mpv",
            "--no-video",
            "--idle=no",
            f"--input-ipc-server={self.socket_path}",
            str(track_path)
        ]
        self.process = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def _send_command(self, cmd_arr):
        if not os.path.exists(self.socket_path):
            return None
        try:
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.settimeout(0.1)
            client.connect(self.socket_path)
            req = json.dumps({"command": cmd_arr}) + "\n"
            client.sendall(req.encode("utf-8"))
            res = client.recv(1024).decode("utf-8")
            client.close()
            if res:
                return json.loads(res.splitlines()[0])
        except Exception:
            return None
        return None

    def get_property(self, prop):
        res = self._send_command(["get_property", prop])
        if res and res.get("error") == "success":
            return res.get("data")
        return None

    def toggle_pause(self):
        self._send_command(["cycle", "pause"])

    def is_running(self):
        if self.process is None:
            return False
        return self.process.poll() is None

    def stop(self):
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=0.5)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
            self.process = None
        if os.path.exists(self.socket_path):
            try:
                os.remove(self.socket_path)
            except OSError:
                pass

def format_time(seconds):
    if seconds is None or seconds < 0:
        return "00:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

def run_tui(stdscr, tracks, folder_path):
    curses.curs_set(0)
    curses.use_default_colors()
    stdscr.nodelay(True)
    stdscr.timeout(100)

    if curses.has_colors():
        curses.start_color()
        curses.init_pair(1, curses.COLOR_GREEN, -1)   # Playing
        curses.init_pair(2, curses.COLOR_CYAN, -1)    # Info / Progress
        curses.init_pair(3, curses.COLOR_YELLOW, -1)  # Controls
        curses.init_pair(4, curses.COLOR_RED, -1)     # Paused

    current_idx = 0
    mpv = MPVController()
    mpv.start(tracks[current_idx])

    paused = False
    last_h, last_w = -1, -1

    def draw_line(y, text, attr=0):
        if 0 <= y < h:
            stdscr.move(y, 0)
            stdscr.clrtoeol()
            x = max(0, (w - len(text)) // 2)
            try:
                stdscr.addstr(y, x, text[:w-1], attr)
            except curses.error:
                pass

    while True:
        h, w = stdscr.getmaxyx()

        # Only erase screen if window dimensions changed
        if (h, w) != (last_h, last_w):
            stdscr.erase()
            last_h, last_w = h, w

        ch = stdscr.getch()
        if ch in (ord('q'), ord('Q'), 27):  # 'q' or ESC
            break
        elif ch in (curses.KEY_RIGHT, ord('n')):  # Right Arrow -> Next
            current_idx = (current_idx + 1) % len(tracks)
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()
        elif ch in (curses.KEY_LEFT, ord('p')):  # Left Arrow -> Previous
            current_idx = (current_idx - 1 + len(tracks)) % len(tracks)
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()
        elif ch == ord(' '):  # Space -> Pause / Resume
            mpv.toggle_pause()
            paused = not paused
        elif ch in (ord('r'), ord('R')):  # R -> Reshuffle
            random.shuffle(tracks)
            current_idx = 0
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()

        pos = mpv.get_property("time-pos")
        dur = mpv.get_property("duration")
        is_paused_mpv = mpv.get_property("pause")
        if is_paused_mpv is not None:
            paused = is_paused_mpv

        # Auto-play next track when current track finishes
        if not mpv.is_running() and not paused:
            current_idx = (current_idx + 1) % len(tracks)
            mpv.start(tracks[current_idx])
            stdscr.erase()

        # Header
        header = " 📖 QURAN RECITATIONS PLAYER "
        draw_line(1, header, curses.A_BOLD)
        line_str = "─" * min(w - 4, 50)
        draw_line(2, line_str)

        # Track Info
        current_file = tracks[current_idx]
        track_title = current_file.stem
        idx_str = f"Track {current_idx + 1} of {len(tracks)}"

        max_title_len = max(10, w - 8)
        disp_title = track_title if len(track_title) <= max_title_len else track_title[:max_title_len - 3] + "..."

        draw_line(4, idx_str, curses.color_pair(2) if curses.has_colors() else curses.A_NORMAL)

        status_prefix = "⏸ PAUSED: " if paused else "▶ NOW PLAYING: "
        status_color = curses.color_pair(4) if paused else (curses.color_pair(1) if curses.has_colors() else curses.A_BOLD)

        full_status = f"{status_prefix}{disp_title}"
        draw_line(6, full_status, status_color | curses.A_BOLD)

        # Time & Progress
        pos_sec = pos if pos is not None else 0
        dur_sec = dur if dur is not None else 0
        time_text = f"{format_time(pos_sec)} / {format_time(dur_sec)}"
        draw_line(8, time_text)

        bar_width = min(w - 10, 40)
        if bar_width > 5 and dur_sec > 0:
            filled = int(bar_width * (pos_sec / dur_sec))
            filled = min(bar_width, max(0, filled))
            bar = "█" * filled + "░" * (bar_width - filled)
            bar_str = f"[{bar}]"
            draw_line(9, bar_str, curses.color_pair(2) if curses.has_colors() else curses.A_NORMAL)
        else:
            draw_line(9, "")

        # Controls
        controls = "[←] Prev   [Space] Pause   [→] Next   [R] Reshuffle   [Q] Quit"
        draw_line(max(11, h - 2), controls, curses.color_pair(3) if curses.has_colors() else curses.A_DIM)

        stdscr.refresh()
        time.sleep(0.1)

    mpv.stop()

def main():
    folder = get_recitations_dir()
    print("Scanning audio recitations...")
    tracks = scan_audio_files(folder)

    if not tracks:
        print(f"❌ No audio files found in: {folder}")
        print("Supported formats: .mp3, .m4a, .flac, .wav, .ogg, .opus, .aac, .wma")
        sys.exit(1)

    print(f"✓ Found {len(tracks)} recitation tracks. Shuffling...")
    random.shuffle(tracks)

    try:
        curses.wrapper(run_tui, tracks, folder)
    except KeyboardInterrupt:
        pass
    print("\nQuran Player closed.\n")

if __name__ == "__main__":
    main()
