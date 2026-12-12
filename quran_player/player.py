"""Sound: mpv plays the queue, cava supplies the live bars."""

import json
import os
import select
import socket
import subprocess
import tempfile

from .task import Task

MPRIS = ("/etc/mpv/scripts/mpris.so", "/usr/lib/mpv-mpris/mpris.so")


class Player:
    """One mpv process that holds the whole queue, so it also handles next,
    repeat, unreadable files and (with mpv-mpris) the media keys."""

    WATCHED = ("path", "pause", "duration", "time-pos")

    def __init__(self, extra=()):
        ours, theirs = socket.socketpair()
        command = [
            "mpv", "--no-config", "--no-terminal", "--idle=yes", "--no-video", "--ytdl=no", "--osc=no",
            "--audio-client-name=quran-player",
            # mpv quits when this connection closes, so it can never outlive us.
            f"--input-ipc-client=fd://{theirs.fileno()}",
        ]
        script = next(filter(os.path.exists, MPRIS), None)
        if script:
            command.append(f"--script={script}")
        self.process = subprocess.Popen(
            [*command, *extra], pass_fds=[theirs.fileno()], start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        theirs.close()
        self.socket = ours
        self.buffer = b""
        self.state = dict.fromkeys(self.WATCHED)
        self.ready = False
        self.loading = None  # a Task while mpv opens a file
        for number, name in enumerate(self.WATCHED, 1):
            self.send("observe_property", number, name)

    def fileno(self):
        return self.socket.fileno()

    def send(self, *command):
        self._send([command])

    def _send(self, commands):
        try:
            for command in commands:
                self.socket.sendall(json.dumps({"command": command}).encode() + b"\n")
                # Take in replies on the way: with thousands of files both
                # sides could otherwise end up waiting for the other to read.
                if len(commands) > 100:
                    self._drain()
        except OSError:
            pass  # mpv is gone; pump() reports it

    def _drain(self):
        try:
            self.buffer += self.socket.recv(65536, socket.MSG_DONTWAIT)
        except BlockingIOError:
            pass

    def pump(self):
        """Read news from mpv. True when something other than the clock changed."""
        try:
            data = self.socket.recv(65536)
        except ConnectionResetError:
            data = b""
        if not data:
            raise RuntimeError("mpv stopped unexpectedly.")
        *lines, self.buffer = (self.buffer + data).split(b"\n")
        changed = False
        for line in lines:
            event = json.loads(line.decode("utf-8", "replace"))
            if event.get("event") == "property-change":
                self.state[event["name"]] = event.get("data")
                changed |= event["name"] != "time-pos"
            elif event.get("event") == "start-file":
                self.loading = Task("Opening the file")
                changed = True
            elif event.get("event") in ("playback-restart", "idle"):
                self.loading = None
                self.ready = changed = True
        return changed

    def play(self, paths, index):
        # While mpv starts up (some 50 ms) it would begin at the first file instead.
        while not self.ready and select.select([self], [], [], 1)[0]:
            self.pump()
        self._send([
            ("stop",),
            *(("loadfile", path, "append") for path in paths),
            ("playlist-play-index", index),
            ("set_property", "pause", False),
        ])

    def reorder(self, paths, index):
        """New order around the file that is playing, without interrupting it."""
        self._send([
            ("playlist-clear",),  # keeps the current file
            *(("loadfile", path, "append") for i, path in enumerate(paths) if i != index),
            ("playlist-move", 0, index + 1),
        ])

    def repeat(self, mode):
        self.send("set_property", "loop-playlist", "inf" if mode == "all" else "no")
        self.send("set_property", "loop-file", "inf" if mode == "one" else "no")

    def close(self):
        self.socket.close()
        try:
            self.process.wait(1)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


class Bars:
    """Live levels (0 to 1) of what the speakers play."""

    TOP = 1000

    def __init__(self, count, source="auto"):
        self.levels = [0.0] * count
        self.buffer = b""
        self.config = tempfile.NamedTemporaryFile("w", prefix="quran-player-", suffix=".conf")
        self.config.write(
            f"[general]\nbars = {count}\nframerate = 30\n"
            f"[input]\nsource = {source}\n"
            "[output]\nmethod = raw\nraw_target = /dev/stdout\ndata_format = ascii\n"
            f"ascii_max_range = {self.TOP}\nchannels = mono\n"
        )
        self.config.flush()
        self.process = subprocess.Popen(
            ["cava", "-p", self.config.name], start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )

    def fileno(self):
        return self.process.stdout.fileno()

    def pump(self):
        """Read the newest frame. True when the levels changed."""
        data = os.read(self.fileno(), 65536)
        if not data:
            raise EOFError
        before = self.levels
        *frames, self.buffer = (self.buffer + data).split(b"\n")
        if frames:
            levels = [int(v) / self.TOP for v in frames[-1].split(b";") if v.isdigit()]
            if len(levels) == len(self.levels):
                self.levels = levels
        return self.levels != before

    def close(self):
        self.process.terminate()
        self.process.stdout.close()
        self.process.wait()
        self.config.close()
