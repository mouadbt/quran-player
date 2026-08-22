# Quran Player TUI

![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-green.svg)
![Arch Linux](https://img.shields.io/badge/Arch%20Linux-Supported-blueviolet.svg)
![License](https://img.shields.io/badge/license-MIT-orange.svg)

A small vibe-coded terminal player to listen to local Quran recitations in random order. No albums, no libraries, no lyrics, no bloat. Point it to your folder once and it starts playing immediately.

## Table of Contents

- [Features](#features)
- [Installation](#installation)
- [Usage & Keybindings](#usage--keybindings)
- [Window Manager Bindings](#window-manager-bindings)
- [License](#license)

## Features

- Prompts for recitations folder path once and saves it in ~/.config/quran_player/config.json
- Randomly shuffles all tracks automatically on launch
- Fast TUI with progress bar, duration, and track count
- Press Tab or v to toggle between split view and focused full view
- Keyboard navigation (j/k or arrow keys to browse queue, Enter to jump to track)

## Installation

Requires python 3 and mpv installed on Arch Linux:

```bash
sudo pacman -S python mpv git
```

Install using the installer script:

```bash
git clone https://github.com/mouadbt/quran-player.git
cd quran-player
chmod +x install.sh
./install.sh
```

> **Note:** `~/.local/bin` must be in your `$PATH` (it usually is on Arch — log out and back in if `quran-player` is not found).

Or build on Arch Linux with makepkg:

```bash
makepkg -si
```

## Usage & Keybindings

Run in terminal:

```bash
quran-player
```

Or open via rofi, wofi, or application launcher.

| Key | Action |
| --- | --- |
| q / Esc | Quit |
| Tab / v | Toggle view mode |
| Space | Pause / Resume |
| Right / l / n | Next track |
| Left / h / p | Previous track |
| j / Down | Move down queue |
| k / Up | Move up queue |
| Enter | Play selected track |
| r | Reshuffle queue |

## Window Manager Bindings

i3 (~/.config/i3/config):
```i3
bindsym $mod+Shift+q exec --no-startup-id i3-sensible-terminal -e quran-player
```

Hyprland (~/.config/hypr/hyprland.conf):
```hyprland
bind = $mainMod SHIFT, Q, exec, kitty -e quran-player
```

## License

MIT
