# Maintainer: Mouad <mouadbt@users.noreply.github.com>
pkgname=one-desktop-quran-player-git
pkgver=2.2.0
pkgrel=1
pkgdesc="Terminal player for your own Quran recordings"
arch=('any')
url="https://github.com/mouadbt/one-desktop-quran-player"
license=('AGPL-3.0-only')
depends=('python' 'mpv' 'ffmpeg')
makedepends=('git')
optdepends=('cava: live audio bars'
            'mpv-mpris: media keys')
provides=('one-desktop-quran-player')
conflicts=('one-desktop-quran-player' 'quran-player')
replaces=('quran-player-git')
source=("git+$url.git")
sha256sums=('SKIP')

package() {
    cd "$srcdir/${pkgname%-git}"
    DESTDIR="$pkgdir" PREFIX=/usr ./install.sh
    install -Dm644 -t "$pkgdir/usr/share/licenses/$pkgname" LICENSE
}
