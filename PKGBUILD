# Maintainer: Mouad <mouadbt@users.noreply.github.com>
pkgname=quran-player-git
pkgver=1.0.0
pkgrel=1
pkgdesc="Minimal aesthetic terminal TUI player for Quran recitations (Arch Linux / i3 / Hyprland)"
arch=('any')
url="https://github.com/mouadbt/quran-player"
license=('MIT')
depends=('python' 'mpv')
makedepends=('git')
provides=('quran-player')
conflicts=('quran-player')
source=("git+$url.git")
sha256sums=('SKIP')

package() {
    cd "$srcdir/${pkgname%-git}"
    install -Dm755 quran_player.py "$pkgdir/usr/bin/quran-player"
    install -Dm644 quran-player.desktop "$pkgdir/usr/share/applications/quran-player.desktop"
}
