#!/usr/bin/env python3
"""
Minimal Terminal Quran Recitations Player (TUI)
Enhanced UI inspired by torrent-tui & kew aesthetics:
- Dual-panel box layout with sidebar, now playing card, and scrollable track queue
- Layout Toggle [Tab / v]: Mode 0 (Split View) vs Mode 1 (Kew Mode: Queue in Sidebar, Expanded Now Playing with ASCII Art)
- ASCII Album Cover Art rendering via chafa (with fallback Quran Calligraphy badge)
- Full vim/arrow key navigation (j/k/up/down, Enter to jump, Space to pause)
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
    print("       📖 QURAN RECITATIONS TERMINAL PLAYER       ")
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

def get_ascii_art(track_path, max_w=30, max_h=8):
    max_w = max(15, min(max_w, 40))
    max_h = max(5, min(max_h, 10))

    cover_file = "/tmp/quran_cover.jpg"
    if os.path.exists(cover_file):
        try:
            os.remove(cover_file)
        except OSError:
            pass

    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(track_path), "-an", "-vcodec", "copy", cover_file],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1
        )
    except Exception:
        pass

    if not os.path.exists(cover_file) or os.path.getsize(cover_file) == 0:
        folder = track_path.parent
        for fname in ["cover.jpg", "cover.png", "folder.jpg", "folder.png", "art.jpg"]:
            img_p = folder / fname
            if img_p.exists():
                cover_file = str(img_p)
                break

    if os.path.exists(cover_file) and os.path.getsize(cover_file) > 0:
        try:
            res = subprocess.run(
                ["chafa", f"--size={max_w}x{max_h}", "--symbols=ascii", cover_file],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=1
            )
            if res.stdout.strip():
                return res.stdout.splitlines()
        except Exception:
            pass

    fallback_art = [
        "           ╭───────────────╮           ",
        "           │   ﷽   │           ",
        "         ┌─┴───────────────┴─┐         ",
        "       ┌─┘                   └─┐       ",
        "      ┌┘     📖 QURAN KARIM    └┐      ",
        "      │    ─────────────────    │      ",
        "      └─┐                     ┌─┘      ",
        "        └─────────────────────┘        "
    ]
    return fallback_art

def draw_box(stdscr, y, x, height, width, title="", attr=0):
    if height < 2 or width < 2:
        return
    top_line = "┌" + ("─" * (width - 2)) + "┐"
    if title:
        title_str = f" {title} "
        if len(title_str) < width - 4:
            top_line = "┌─" + title_str + ("─" * (width - 4 - len(title_str))) + "┐"
    
    try:
        stdscr.addstr(y, x, top_line[:width], attr)
    except curses.error:
        pass

    for i in range(1, height - 1):
        try:
            stdscr.addstr(y + i, x, "│", attr)
            stdscr.addstr(y + i, x + width - 1, "│", attr)
        except curses.error:
            pass

    bot_line = "└" + ("─" * (width - 2)) + "┘"
    try:
        stdscr.addstr(y + height - 1, x, bot_line[:width], attr)
    except curses.error:
        pass

def safe_addstr(stdscr, y, x, text, attr=0, max_w=0):
    h, w = stdscr.getmaxyx()
    if y < 0 or y >= h or x < 0 or x >= w:
        return
    avail = (max_w if max_w > 0 else w - x) - 1
    if avail <= 0:
        return
    try:
        stdscr.addstr(y, x, text[:avail], attr)
    except curses.error:
        pass

def render_queue(stdscr, tracks, current_idx, selected_idx, scroll_offset, start_y, start_x, max_rows, max_width, c_cyan, c_green):
    visible_rows = max_rows
    if selected_idx < scroll_offset:
        scroll_offset = selected_idx
    elif selected_idx >= scroll_offset + visible_rows:
        scroll_offset = selected_idx - visible_rows + 1

    for r in range(visible_rows):
        item_idx = scroll_offset + r
        if item_idx >= len(tracks):
            break

        row_y = start_y + r
        track_file = tracks[item_idx]
        stem = track_file.stem

        is_playing_item = item_idx == current_idx
        is_selected_item = item_idx == selected_idx

        prefix = "> " if is_selected_item else "  "
        play_icon = "▶ " if is_playing_item else "  "

        row_str = f"{prefix}{play_icon}{item_idx + 1:2d}. {stem}"

        if is_selected_item:
            attr = c_cyan | curses.A_REVERSE | curses.A_BOLD
        elif is_playing_item:
            attr = c_green | curses.A_BOLD
        else:
            attr = curses.A_NORMAL

        safe_addstr(stdscr, row_y, start_x, row_str, attr, max_w=max_width)
    return scroll_offset

def run_tui(stdscr, tracks, folder_path):
    curses.curs_set(0)
    curses.use_default_colors()
    stdscr.nodelay(True)
    stdscr.timeout(100)

    if curses.has_colors():
        curses.start_color()
        curses.init_pair(1, curses.COLOR_CYAN, -1)     # Primary headers / Accent
        curses.init_pair(2, curses.COLOR_GREEN, -1)    # Active selection / Playing
        curses.init_pair(3, curses.COLOR_BLUE, -1)     # Box borders / Progress meter
        curses.init_pair(4, curses.COLOR_YELLOW, -1)   # Warnings / Paused
        curses.init_pair(5, curses.COLOR_MAGENTA, -1)  # Secondary labels

    c_cyan = curses.color_pair(1) if curses.has_colors() else curses.A_BOLD
    c_green = curses.color_pair(2) if curses.has_colors() else curses.A_BOLD
    c_blue = curses.color_pair(3) if curses.has_colors() else curses.A_DIM
    c_yellow = curses.color_pair(4) if curses.has_colors() else curses.A_BOLD
    c_magenta = curses.color_pair(5) if curses.has_colors() else curses.A_NORMAL

    current_idx = 0
    selected_idx = 0
    scroll_offset = 0
    layout_mode = 0  # 0: Split View, 1: Kew Mode (Queue in Sidebar, Big Now Playing with ASCII Art)

    mpv = MPVController()
    mpv.start(tracks[current_idx])

    paused = False
    last_h, last_w = -1, -1
    current_art = None
    last_art_track = None

    while True:
        h, w = stdscr.getmaxyx()

        if h < 12 or w < 50:
            stdscr.erase()
            safe_addstr(stdscr, 1, 2, "Terminal window too small! Please enlarge.", c_yellow)
            stdscr.refresh()
            time.sleep(0.1)
            ch = stdscr.getch()
            if ch in (ord('q'), ord('Q'), 27):
                break
            continue

        if (h, w) != (last_h, last_w):
            stdscr.erase()
            last_h, last_w = h, w

        # Reload ASCII artwork when track changes
        if last_art_track != tracks[current_idx]:
            last_art_track = tracks[current_idx]
            current_art = get_ascii_art(tracks[current_idx], max_w=min(36, w // 2), max_h=min(8, h // 3))

        ch = stdscr.getch()
        if ch in (ord('q'), ord('Q'), 27):  # 'q' or ESC -> Quit
            break
        elif ch in (9, ord('v'), ord('V')):  # Tab or 'v' -> Toggle Layout Mode
            layout_mode = 1 if layout_mode == 0 else 0
            stdscr.erase()
        elif ch in (curses.KEY_DOWN, ord('j')):  # Down / j
            if selected_idx < len(tracks) - 1:
                selected_idx += 1
        elif ch in (curses.KEY_UP, ord('k')):  # Up / k
            if selected_idx > 0:
                selected_idx -= 1
        elif ch in (10, 13, curses.KEY_ENTER):  # Enter -> Play selected track
            current_idx = selected_idx
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()
        elif ch in (curses.KEY_RIGHT, ord('l'), ord('n')):  # Right / l -> Next
            current_idx = (current_idx + 1) % len(tracks)
            selected_idx = current_idx
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()
        elif ch in (curses.KEY_LEFT, ord('h'), ord('p')):  # Left / h -> Previous
            current_idx = (current_idx - 1 + len(tracks)) % len(tracks)
            selected_idx = current_idx
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()
        elif ch == ord(' '):  # Space -> Pause / Resume
            mpv.toggle_pause()
            paused = not paused
        elif ch in (ord('r'), ord('R')):  # Reshuffle
            random.shuffle(tracks)
            current_idx = 0
            selected_idx = 0
            scroll_offset = 0
            mpv.start(tracks[current_idx])
            paused = False
            stdscr.erase()

        pos = mpv.get_property("time-pos")
        dur = mpv.get_property("duration")
        is_paused_mpv = mpv.get_property("pause")
        if is_paused_mpv is not None:
            paused = is_paused_mpv

        if not mpv.is_running() and not paused:
            current_idx = (current_idx + 1) % len(tracks)
            selected_idx = current_idx
            mpv.start(tracks[current_idx])
            stdscr.erase()

        sidebar_w = max(24, min(32, w // 3 if layout_mode == 1 else w // 4))
        right_w = w - sidebar_w

        current_track = tracks[current_idx]
        title_stem = current_track.stem

        pos_sec = pos if pos is not None else 0
        dur_sec = dur if dur is not None else 0
        pos_str = format_time(pos_sec)
        dur_str = format_time(dur_sec)

        pct = int((pos_sec / dur_sec) * 100) if dur_sec > 0 else 0
        pct_str = f" {pct}% "

        if layout_mode == 0:
            # =========================================================
            # MODE 0: Standard Split View
            # =========================================================
            top_h = 10
            queue_h = max(3, h - top_h - 1)

            # 1. Left Sidebar
            draw_box(stdscr, 0, 0, h - 1, sidebar_w, title=" quran-tui ", attr=c_blue)
            safe_addstr(stdscr, 2, 2, "Status", c_magenta | curses.A_BOLD)
            status_text = "⏸ Paused" if paused else "▶ Playing"
            safe_addstr(stdscr, 3, 4, status_text, (c_yellow if paused else c_green) | curses.A_BOLD)

            safe_addstr(stdscr, 6, 2, "Library", c_magenta | curses.A_BOLD)
            safe_addstr(stdscr, 7, 4, f"Files: {len(tracks)}", c_cyan | curses.A_BOLD)

            safe_addstr(stdscr, 9, 2, "Source Folder", c_magenta | curses.A_BOLD)
            safe_addstr(stdscr, 10, 4, folder_path.name, c_cyan, max_w=sidebar_w - 5)

            # 2. Top Right Box (Now Playing Card)
            draw_box(stdscr, 0, sidebar_w, top_h, right_w, title=" Now Playing ", attr=c_blue)
            playing_badge = "⏸ PAUSED" if paused else "▶ PLAYING"
            safe_addstr(stdscr, 1, sidebar_w + 3, playing_badge, (c_yellow if paused else c_green) | curses.A_BOLD)
            track_counter = f"Track {current_idx + 1} of {len(tracks)}"
            safe_addstr(stdscr, 1, sidebar_w + right_w - len(track_counter) - 3, track_counter, c_magenta)

            title_max_w = right_w - 6
            disp_title = title_stem if len(title_stem) <= title_max_w else title_stem[:title_max_w - 3] + "..."
            safe_addstr(stdscr, 3, sidebar_w + 3, disp_title, curses.A_BOLD | (c_green if not paused else c_yellow))
            safe_addstr(stdscr, 4, sidebar_w + 3, "─" * (right_w - 6), c_blue)

            safe_addstr(stdscr, 6, sidebar_w + 3, f"{pos_str} / {dur_str}", c_cyan)

            # Progress Bar
            bar_start_x = sidebar_w + 3
            bar_avail_w = right_w - 6
            if bar_avail_w > 10 and dur_sec > 0:
                filled_len = int(bar_avail_w * (pos_sec / dur_sec))
                filled_len = min(bar_avail_w, max(0, filled_len))
                bar_chars = ["━" if i < filled_len else "─" for i in range(bar_avail_w)]
                if bar_avail_w > len(pct_str) + 4:
                    mid = bar_avail_w // 2
                    start_p = mid - (len(pct_str) // 2)
                    for k, char in enumerate(pct_str):
                        if 0 <= start_p + k < bar_avail_w:
                            bar_chars[start_p + k] = char
                bar_rendered = "".join(bar_chars)
                safe_addstr(stdscr, 7, bar_start_x, bar_rendered[:filled_len], c_green | curses.A_BOLD)
                safe_addstr(stdscr, 7, bar_start_x + filled_len, bar_rendered[filled_len:], c_blue)

            # 3. Bottom Right Box (Queue List)
            draw_box(stdscr, top_h, sidebar_w, queue_h, right_w, title=" Recitation Queue ", attr=c_blue)
            safe_addstr(stdscr, top_h + 1, sidebar_w + 2, "  #   Recitation Track Name", c_cyan | curses.A_BOLD)
            scroll_offset = render_queue(stdscr, tracks, current_idx, selected_idx, scroll_offset, top_h + 2, sidebar_w + 2, queue_h - 3, right_w - 4, c_cyan, c_green)

        else:
            # =========================================================
            # MODE 1: Kew Mode (Queue in Sidebar, Big Now Playing + ASCII Art)
            # =========================================================
            # 1. Left Sidebar (Houses Recitation Queue)
            draw_box(stdscr, 0, 0, h - 1, sidebar_w, title=f" Queue ({len(tracks)}) ", attr=c_blue)
            scroll_offset = render_queue(stdscr, tracks, current_idx, selected_idx, scroll_offset, 1, 1, h - 3, sidebar_w - 2, c_cyan, c_green)

            # 2. Expanded Now Playing Right Panel
            right_h = h - 1
            draw_box(stdscr, 0, sidebar_w, right_h, right_w, title=" Now Playing ", attr=c_blue)

            playing_badge = "⏸ PAUSED" if paused else "▶ PLAYING"
            safe_addstr(stdscr, 1, sidebar_w + 3, playing_badge, (c_yellow if paused else c_green) | curses.A_BOLD)
            track_counter = f"Track {current_idx + 1} of {len(tracks)}"
            safe_addstr(stdscr, 1, sidebar_w + right_w - len(track_counter) - 3, track_counter, c_magenta)

            title_max_w = right_w - 6
            disp_title = title_stem if len(title_stem) <= title_max_w else title_stem[:title_max_w - 3] + "..."
            safe_addstr(stdscr, 3, sidebar_w + 3, disp_title, curses.A_BOLD | (c_green if not paused else c_yellow))
            safe_addstr(stdscr, 4, sidebar_w + 3, "─" * (right_w - 6), c_blue)

            # ASCII Art Display Box in Center
            if current_art:
                art_y = 5
                for idx, line in enumerate(current_art):
                    if art_y + idx < right_h - 4:
                        art_x = sidebar_w + max(2, (right_w - len(line)) // 2)
                        safe_addstr(stdscr, art_y + idx, art_x, line, c_cyan)

            # Bottom Progress & Time Metrics in Card
            p_y = right_h - 3
            safe_addstr(stdscr, p_y - 1, sidebar_w + 3, f"{pos_str} / {dur_str}", c_cyan)

            bar_start_x = sidebar_w + 3
            bar_avail_w = right_w - 6
            if bar_avail_w > 10 and dur_sec > 0:
                filled_len = int(bar_avail_w * (pos_sec / dur_sec))
                filled_len = min(bar_avail_w, max(0, filled_len))
                bar_chars = ["━" if i < filled_len else "─" for i in range(bar_avail_w)]
                if bar_avail_w > len(pct_str) + 4:
                    mid = bar_avail_w // 2
                    start_p = mid - (len(pct_str) // 2)
                    for k, char in enumerate(pct_str):
                        if 0 <= start_p + k < bar_avail_w:
                            bar_chars[start_p + k] = char
                bar_rendered = "".join(bar_chars)
                safe_addstr(stdscr, p_y, bar_start_x, bar_rendered[:filled_len], c_green | curses.A_BOLD)
                safe_addstr(stdscr, p_y, bar_start_x + filled_len, bar_rendered[filled_len:], c_blue)

        # -------------------------------------------------------------
        # Footer Bar
        # -------------------------------------------------------------
        footer_y = h - 1
        stdscr.move(footer_y, 0)
        stdscr.clrtoeol()

        left_footer = f" 🔊 {len(tracks)} Recitations"
        right_footer = "Tab/v toggle view  j/k select  Enter play  Space pause  ←/→ skip  r shuffle  q quit "

        safe_addstr(stdscr, footer_y, 0, left_footer, c_blue, max_w=sidebar_w)
        safe_addstr(stdscr, footer_y, max(sidebar_w + 2, w - len(right_footer) - 1), right_footer, c_cyan | curses.A_DIM)

        stdscr.refresh()
        time.sleep(0.05)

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
