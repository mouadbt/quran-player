"""Starts everything and waits for keys, mpv, cava and finished background work."""

import os
import queue
import select
import shutil
import signal
import sys
import threading
import time
from collections import deque

from . import config, ui
from .app import App
from .player import Bars, Player
from .term import Terminal

TICK = 0.25  # clock refresh while playing
SPIN = 0.1  # the same while the user has to wait
ASK_COLORS = 5  # seconds between looks at the theme, so pywal changes show up


def run(terminal, player, cfg):
    finished = queue.SimpleQueue()
    wake_out, wake_in = os.pipe()
    os.set_blocking(wake_in, False)

    def wake(*_):
        try:
            os.write(wake_in, b"x")
        except BlockingIOError:
            pass  # already awake

    def background(work, done):
        def job():
            try:
                finished.put((done, work(), None))
            except Exception as error:
                finished.put((None, None, error))
            wake()

        threading.Thread(target=job, daemon=True).start()

    signal.signal(signal.SIGWINCH, wake)
    app = App(cfg, player, background)
    bars, asked = None, 0.0
    events = deque()  # keys and clicks that are still to be handled
    try:
        while app.running:
            app.levels = bars.levels if bars else []
            app.images, app.cell = terminal.images, terminal.cell()
            app.load_cover()
            terminal.paint(ui.draw(app, *terminal.size()))

            wanted = app.screen == "playing" and cfg["view"] == "bars" and not app.bars_note
            if wanted and not bars:
                if shutil.which("cava"):
                    bars = Bars(ui.BARS)
                else:
                    app.bars_note = "Install cava to see live bars."
                    continue
            elif bars and not wanted:
                bars.close()
                bars = None

            now = time.monotonic()
            if now - asked >= ASK_COLORS:
                terminal.ask_colors()
                asked = now

            # Sleep until something visible can have changed.
            moving = app.now and not player.state["pause"]
            until = now + (SPIN if app.busy else TICK if moving else ASK_COLORS)
            changed = False
            while app.running and not changed and (left := until - time.monotonic()) > 0:
                sources = [terminal.fd, wake_out, player, *([bars] if bars else [])]
                ready = select.select(sources, [], [], left)[0]
                if player in ready and player.pump():
                    app.player_changed()
                    changed = True
                if wake_out in ready:
                    os.read(wake_out, 4096)
                    changed = True
                    while not finished.empty():
                        done, result, error = finished.get()
                        if error:
                            raise error
                        done(result)
                if bars in ready:
                    try:
                        changed |= bars.pump()
                    except EOFError:
                        app.bars_note = "cava stopped."
                        changed = True
                if terminal.fd in ready:
                    for event in terminal.read():
                        if event[0] == "color":
                            changed |= terminal.theme.learn(*event[1:])
                        elif event[0] == "images":
                            terminal.images = changed = True
                        else:
                            events.append(event)
                changed |= handle(app, terminal, events)
    finally:
        app.running = False
        if bars:
            bars.close()
        if cfg["folders"]:
            config.save(cfg)
        app.save_lengths()


def handle(app, terminal, events):
    """Act on keys and clicks. While the user has to wait they are dropped. Only
    in the first moment they are kept: most work is over before anyone notices."""
    changed = False
    while events and app.running:
        if app.busy:
            if app.busy.visible:
                events.clear()
            break
        kind, *details = events.popleft()
        changed = True
        if kind == "key":
            app.key(*details)
        elif kind == "wheel":
            app.wheel(*details)
        elif kind == "click":
            action = ui.draw(app, *terminal.size()).hit(*details)
            if action:
                action()
    return changed


def main():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("quran-player needs a terminal.")
    if not shutil.which("mpv"):
        sys.exit("mpv is missing. Install it with: sudo pacman -S mpv")
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))
    cfg = config.load()
    player = Player()
    try:
        with Terminal() as terminal:
            run(terminal, player, cfg)
    except KeyboardInterrupt:
        pass
    except RuntimeError as error:
        sys.exit(str(error))
    finally:
        player.close()


if __name__ == "__main__":
    main()
