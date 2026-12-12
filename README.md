# Quran Player

A terminal player for your own Quran recordings. Pick your folders once, then search, sort and play. It uses the colours of your terminal theme and follows them when they change (pywal included).

```
┌ Queue 18/114 ───────────── « ┐ ┌ Now Playing ───────────── cover ─ bars ─ off ┐
│   017 Al-Isra          28:14 │ │                                              │
│ ▶ 018 Al-Kahf          31:20 │ │                018_al-kahf.mp3               │
│   019 Maryam           17:42 │ │   ━━━━━━━━━━━━━━━━╺━━━━━━━━━━━━━━━━━━━━━━━   │
│   020 Ta-Ha            24:05 │ │   12:32                     -18:48 / 31:20   │
│   021 Al-Anbiya        22:31 │ │           |◀    «     ||     »    ▶|         │
└──────────────────────────────┘ └──────────────────────────────────────────────┘
```

## Install

```bash
sudo pacman -S python mpv
git clone https://github.com/mouadbt/quran-player.git
cd quran-player
./install.sh
```

This installs into `~/.local`. To build an Arch package instead, run `makepkg -si`.

Optional: `cava` for the live bars, `mpv-mpris` for media keys.

Start it with `quran-player`, or from rofi or any app launcher.

## Keys

The mouse works too.

| Key | Action |
| --- | --- |
| `1` `2` | Now Playing, Library |
| `space` | Play or pause |
| `←` `→` | Back or forward 10 seconds |
| `n` `p` | Next or previous |
| `j` `k` `↓` `↑` | Move in the list |
| `enter` | Play the selected file |
| `s` | Shuffle on or off |
| `r` | Repeat: off, all, one |
| `f` | Change folders |
| `q` | Quit |

| Library | Action |
| --- | --- |
| `/` | Search (`enter` plays the match, `esc` clears) |
| `o` | Sort by date, name or length |
| `O` | Reverse the order (or click the active sort button) |

| Now Playing | Action |
| --- | --- |
| `v` | View: cover, bars, off |
| `tab` | Show or hide the queue |

## Good to know

- Your recordings are only read, never changed.
- The queue is the whole library in its current sort order.
- `018_al-kahf.mp3` shows as "018 Al-Kahf". A file named just `018.mp3` gets its surah name.
- The cover is the picture inside the file, or else `cover`, `folder` or `front` (`.jpg`, `.png`, `.webp`) next to it. Without one you see a star. Covers need a terminal with the kitty graphics protocol, such as kitty or Ghostty.
- While something takes time, such as reading the lengths of a new folder, the app shows its progress and takes no input. `Ctrl+C` always quits.
- The volume is that of your system.
- The bars show everything your speakers play, not only this app.
- Settings are in `~/.config/quran_player/config.json`, cached lengths in `~/.cache/quran_player/`.

## Window manager

i3:

```
bindsym $mod+Shift+q exec --no-startup-id i3-sensible-terminal -e quran-player
```

Hyprland:

```
bind = $mainMod SHIFT, Q, exec, kitty -e quran-player
```

## Development

```bash
python3 -m quran_player
python3 -m unittest
```

## License

MIT
