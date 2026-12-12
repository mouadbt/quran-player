#!/bin/sh
# Installs into ~/.local, or into $PREFIX (and $DESTDIR, for packages).
set -eu
cd "$(dirname "$0")"

prefix=${PREFIX:-$HOME/.local}
dest=${DESTDIR:-}$prefix
lib=$prefix/lib/quran-player

install -Dm644 -t "$dest/lib/quran-player/quran_player" quran_player/*.py
install -Dm644 -t "$dest/share/applications" quran-player.desktop
mkdir -p "$dest/bin"
cat > "$dest/bin/quran-player" <<END
#!/usr/bin/env python3
import sys

sys.path.insert(0, "$lib")
from quran_player.__main__ import main

main()
END
chmod 755 "$dest/bin/quran-player"

echo "Installed $prefix/bin/quran-player"
command -v mpv > /dev/null || echo "Still needed: sudo pacman -S mpv"
command -v cava > /dev/null || echo "Optional, for the live bars: sudo pacman -S cava"
