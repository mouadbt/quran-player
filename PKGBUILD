# Maintainer: Mouad <mouadbt@users.noreply.github.com>
pkgname=one-tilawa-player-git
pkgver=2.2.1
pkgrel=1
pkgdesc="Terminal player for your own Quran recordings"
arch=('any')
url="https://github.com/mouadbt/one-tilawa-player"
license=('AGPL-3.0-only')
depends=('python' 'mpv' 'ffmpeg')
makedepends=('git')
optdepends=('cava: live audio bars'
            'mpv-mpris: media keys')
provides=('one-tilawa-player')
conflicts=('one-tilawa-player' 'quran-player')
replaces=('quran-player-git')
source=("git+$url.git")
sha256sums=('SKIP')

package() {
    cd "$srcdir/${pkgname%-git}"
    DESTDIR="$pkgdir" PREFIX=/usr ./install.sh
    install -Dm644 -t "$pkgdir/usr/share/licenses/$pkgname" LICENSE
}
