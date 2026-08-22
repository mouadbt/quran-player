#!/usr/bin/env bash
set -e

echo "=================================================="
echo "    🕋 Installing Quran Recitations TUI Player    "
echo "=================================================="

# Check and install mpv on Arch Linux if pacman is available
if command -v pacman &> /dev/null; then
    if ! command -v mpv &> /dev/null; then
        echo "📦 Installing mpv dependency via pacman..."
        sudo pacman -S --needed --noconfirm mpv
    fi
fi

BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"

mkdir -p "$BIN_DIR"
mkdir -p "$DESKTOP_DIR"

# Copy executable script
cp quran_player.py "$BIN_DIR/quran-player"
chmod +x "$BIN_DIR/quran-player"

# Copy desktop launcher
cp quran-player.desktop "$DESKTOP_DIR/quran-player.desktop"

# System-wide install option if run with sudo
if [ "$EUID" -eq 0 ]; then
    cp quran_player.py /usr/local/bin/quran-player
    chmod +x /usr/local/bin/quran-player
    cp quran-player.desktop /usr/share/applications/quran-player.desktop
    echo "✓ Installed system-wide to /usr/local/bin/quran-player"
fi

echo ""
echo "✓ Installed executable: $BIN_DIR/quran-player"
echo "✓ Installed desktop launcher: $DESKTOP_DIR/quran-player.desktop"
echo ""
echo "🎉 Installation Complete!"
echo ""
echo "💡 Usage:"
echo "   1. Terminal command:       quran-player"
echo "   2. Application launcher:   Rofi / Wofi / Dmenu / App Menu"
echo "   3. i3 Window Manager config (~/.config/i3/config):"
echo "      bindsym \$mod+Shift+q exec --no-startup-id i3-sensible-terminal -e quran-player"
echo "   4. Hyprland config (~/.config/hypr/hyprland.conf):"
echo "      bind = \$mainMod SHIFT, Q, exec, kitty -e quran-player"
echo ""
