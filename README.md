# One Tilawa Player

![Version](https://img.shields.io/badge/version-2.2.1-purple)
![Linux](https://img.shields.io/badge/Linux-supported-blue?logo=linux&logoColor=white)
![Python](https://img.shields.io/badge/Python-3-blue?logo=python&logoColor=white)
![No Tracking](https://img.shields.io/badge/tracking-none-lightgrey)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-yellow.svg)](LICENSE)

A terminal player for your own Quran recordings. Pick your folders once, then search, sort and play. Half terminal, half Material 3 Expressive: a prompt and a status line, big round buttons, and the colours of your terminal theme.

Free and open-source under AGPL-3.0.

![Now Playing](./screenshots/now-playing.webp)

## Table of Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Usage](#usage)
- [Settings](#settings)
- [Privacy](#privacy)
- [Contributing](#contributing)
- [License](#license)
- [Support](#support)

## Screenshots

![Library](./screenshots/library.webp)

![Search](./screenshots/search.webp)

![Live bars](./screenshots/bars.webp)

![A file without a cover](./screenshots/no-cover.webp)

![First launch](./screenshots/first-launch.webp)

![Waiting indicator](./screenshots/waiting.webp)

![Green terminal theme](./screenshots/theme-green.webp)

![Light terminal theme](./screenshots/theme-light.webp)

## Features

- **Your Own Files**: Add one or more folders, subfolders included. Plays mp3, m4a, m4b, aac, flac, wav, ogg, opus and wma.
- **Terminal Theme**: Takes its colours from your terminal and follows changes while running, pywal included.
- **Search**: Type a name, press `Enter`, and the match plays.
- **Sorting**: By date, name or length, in both directions. The date shows while sorting by it, or always in a wide window.
- **Queue**: The whole library in its current order.
- **One Screen**: Player and list side by side, or on top of each other in an upright window. The list can be hidden.
- **Covers**: Shows the picture inside the file, or the one in its folder.
- **Live Bars**: Optional bars that move with the sound.
- **Surah Names**: A file named just `018.mp3` shows as "018 Al-Kahf".
- **Shuffle and Repeat**: Repeat all or only one.
- **Waiting Indicator**: Slow work shows its progress, and the app takes no input until it is done.
- **Keyboard and Mouse**: Everything works with both.
- **Media Keys**: Work through `mpv-mpris`.

## Tech Stack

- **Python 3**: Standard library only, nothing to install with pip
- **mpv**: Playback
- **ffmpeg**: File lengths and covers
- **cava**: Live bars (optional)
- **mpv-mpris**: Media keys (optional)

## Project Structure

```
one-tilawa-player/
├── quran_player/
│   ├── __main__.py         # Starts the app and waits for input
│   ├── app.py              # State and what every key does
│   ├── ui.py               # Draws the player, the list and the status line
│   ├── shapes.py           # Round boxes, the star, the wave and covers
│   ├── term.py             # Terminal colours, drawing, keys and mouse
│   ├── library.py          # Finds files and reads their details
│   ├── covers.py           # Cover pictures
│   ├── player.py           # mpv and cava
│   ├── task.py             # Work the user has to wait for
│   └── config.py           # Saved settings
├── tests/                  # Unit tests
├── screenshots/            # Screenshots for README
├── install.sh              # Installs into ~/.local
├── PKGBUILD                # Arch package
└── quran-player.desktop    # App launcher entry
```

## Installation

### From Source (Recommended)

1. Install what it needs:

```bash
sudo pacman -S python mpv ffmpeg
```

2. Clone and install into `~/.local`:

```bash
git clone https://github.com/mouadbt/one-tilawa-player.git
cd one-tilawa-player
./install.sh
```

3. Optional, for the live bars and media keys:

```bash
sudo pacman -S cava mpv-mpris
```

> Note: On other Linux distributions, install the same programs with your own package manager.

### Arch Package

In the cloned folder:

```bash
makepkg -si
```

### Development Mode

Run it without installing, and run the tests:

```bash
python3 -m quran_player
python3 -m unittest
```

## Usage

Start it with `quran-player`, or open **One Tilawa Player** from your app launcher. On the first launch, add the folders that hold your recordings.

### Keyboard Shortcuts

**Everywhere**

- `1` / `2` - Queue / Library.
- `Space` - Play or pause.
- `←` / `→` - Back or forward 10 seconds.
- `n` / `p` - Next or previous.
- `j` / `k` or `↓` / `↑` - Move in the list.
- `Enter` - Play the selected file.
- `s` - Shuffle on or off.
- `r` - Repeat off, all or one.
- `v` - Switch between cover, bars and off.
- `Tab` - Show or hide the list.
- `/` - Search. `Enter` plays the match, `Esc` clears.
- `f` - Change folders.
- `?` - Show all keys.
- `q` - Quit.

**Library**

- `o` - Sort by date, name or length.
- `O` - Reverse the order.

### Window Manager

i3:

```
bindsym $mod+Shift+q exec --no-startup-id i3-sensible-terminal -e quran-player
```

Hyprland:

```
bind = $mainMod SHIFT, Q, exec, kitty -e quran-player
```

### Good to Know

- It looks best in kitty 0.40 or newer. Covers, round shapes and the wave need the kitty graphics protocol, big letters the kitty text sizing protocol. Other terminals get a plainer look.
- The icons need a [Nerd Font](https://www.nerdfonts.com).
- The accents are colours 4 (blue) and 5 (magenta) of your terminal theme.
- A cover next to the files must be named `cover`, `folder` or `front` (`.jpg`, `.jpeg`, `.png` or `.webp`).
- The bars rest while nothing plays here. While a tilawa plays, they also pick up sound from other apps.
- The volume is that of your system.
- `Ctrl+C` always quits, even while the app is busy.

## Settings

Saved on their own when you change something in the app:

- **Settings**: `~/.config/quran_player/config.json`
- **File lengths**: `~/.cache/quran_player/lengths.json`, safe to delete

## Privacy

- The app does not collect or send any data, and has no network code.
- Your recordings are only read, never changed.
- Settings stay on your computer.

## Contributing

By submitting a contribution, you agree that your contribution will be licensed under the GNU Affero General Public License v3.0 (AGPL-3.0).

## License

Copyright (C) 2026 Mouad

This project is licensed under the GNU Affero General Public License v3.0 (AGPL-3.0).

See the [LICENSE](LICENSE) file for details.

## Support

If you find a bug or have an idea, open an issue on [GitHub](https://github.com/mouadbt/one-tilawa-player/issues).

---

**Made with ❤️ for the Muslim Ummah**
