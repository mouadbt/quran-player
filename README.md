# Quran Player TUI 📖

![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-green.svg)
![Arch Linux](https://img.shields.io/badge/Arch%20Linux-Supported-blueviolet.svg)
![License](https://img.shields.io/badge/license-MIT-orange.svg)
![WM](https://img.shields.io/badge/i3%20%2F%20Hyprland-Compatible-brightgreen.svg)

A minimal, fast, and elegant terminal TUI player designed exclusively for listening to local Quran recitations in random/shuffled order. Works natively on **Arch Linux**, **i3wm**, **Hyprland**, and all desktop application launchers (Rofi, Wofi, Dmenu).

---

## 📸 Main Preview

![Quran Player TUI Screenshot](screenshots/screenshot.png)

---

## 📋 Table of Contents

- [📸 Main Preview](#-main-preview)
- [✨ Features](#-features)
- [🛠️ Tech Stack](#️-tech-stack)
- [🚀 Getting Started](#-getting-started)
  - [Prerequisites](#prerequisites)
  - [Quick Installation (Arch / Linux)](#quick-installation-arch--linux)
  - [AUR / PKGBUILD Installation](#aur--pkgbuild-installation)
- [📦 Window Manager Integration (i3 / Hyprland)](#-window-manager-integration-i3--hyprland)
- [🎹 Keybindings & Controls](#-keybindings--controls)
- [📄 License](#-license)
- [🙏 Acknowledgments](#-acknowledgments)

---

## 📸 Screenshots Section

| Mode 0: Split View | Mode 1: Expanded Now Playing |
| :---: | :---: |
| Dual-panel view with track queue and status sidebar | Full-width centered view for minimal focus |

---

## ✨ Features

- 🕋 **Zero Bloat**: No lyrics, no online track streaming, no albums, no unnecessary metadata. Just clean local Quran recitation playback.
- 🔀 **Instant Random Shuffle**: Automatically scans your recitations folder and starts playing shuffled tracks instantly upon launch.
- ⚡ **First-Run Memory**: Asks for your recitations folder path once and remembers it automatically in `~/.config/quran_player/config.json`.
- 🖥️ **Dual View Layouts**: Toggle seamlessly (`Tab` / `v`) between **Split View** and **Expanded Centered View**.
- 🎯 **Centered Typography & UI**: Clean horizontal and vertical title centering with custom progress bar meter.
- ⌨️ **Vim & Arrow Key Navigation**: Navigate your queue list with `j`/`k` or `↑`/`↓` and press `Enter` to jump to any track.
- 🚀 **App Launcher Integration**: Ships with a system `.desktop` file for instant launching via **Rofi**, **Wofi**, **dmenu**, or terminal command `quran-player`.

---

## 🛠️ Tech Stack

- **Core**: Python 3 (`curses` module for TUI)
- **Audio Engine**: `mpv` (IPC JSON Socket control)
- **Target OS**: Arch Linux / Hyprland / i3 / Linux Desktop
- **Packaging**: Standard Shell Installer (`install.sh`), Desktop File (`quran-player.desktop`), and Arch `PKGBUILD`.

---

## 🚀 Getting Started

### Prerequisites

On Arch Linux, ensure `python` and `mpv` are installed:

```bash
sudo pacman -S --needed python mpv git
```

### Quick Installation (Arch / Linux)

Run the 1-line installer:

```bash
git clone https://github.com/mouad/quran-player.git
cd quran-player
chmod +x install.sh
./install.sh
```

Now you can open terminal anywhere and type:

```bash
quran-player
```

### AUR / PKGBUILD Installation

On Arch Linux, you can also build directly using `makepkg`:

```bash
makepkg -si
```

---

## 📦 Window Manager Integration (i3 / Hyprland)

### i3 Window Manager (`~/.config/i3/config`)

Add a keybinding to open the player in a float/terminal window:

```i3
bindsym $mod+Shift+q exec --no-startup-id i3-sensible-terminal -e quran-player
```

### Hyprland (`~/.config/hypr/hyprland.conf`)

Add a keybinding to launch in your favorite terminal (e.g. Kitty, Alacritty, Foot):

```hyprland
bind = $mainMod SHIFT, Q, exec, kitty -e quran-player
```

---

## 🎹 Keybindings & Controls

| Keybinding | Action |
| :--- | :--- |
| `q` / `Esc` | Quit player |
| `Tab` / `v` | Toggle View Mode (Split View vs Expanded View) |
| `Space` | Pause / Resume track |
| `→` / `l` / `n` | Next recitation track |
| `←` / `h` / `p` | Previous recitation track |
| `j` / `↓` | Move selection down in track queue |
| `k` / `↑` | Move selection up in track queue |
| `Enter` | Jump & play highlighted recitation track |
| `r` | Reshuffle track queue |

---

## 📄 License

This project is released under the [MIT License](LICENSE).

---

## 🙏 Acknowledgments

- Built with gratitude for listening to Quran recitations cleanly on Arch Linux.
- Inspired by minimal terminal UI tools (`torrent-tui`, `kew`).
- Powered by `mpv` audio engine.
