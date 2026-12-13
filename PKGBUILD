# Maintainer: Mouad <mouadbt@users.noreply.github.com>
pkgname=quran-player-git
pkgver=2.1.1
pkgrel=1
pkgdesc="Terminal player for your own Quran recordings"
arch=('any')
url="https://github.com/mouadbt/quran-player"
license=('MIT')
depends=('python' 'mpv' 'ffmpeg')
makedepends=('git')
optdepends=('cava: live audio bars'
            'mpv-mpris: media keys')
provides=('quran-player')
conflicts=('quran-player')
source=("git+$url.git")
sha256sums=('SKIP')

package() {
    cd "$srcdir/${pkgname%-git}"
    DESTDIR="$pkgdir" PREFIX=/usr ./install.sh
    install -Dm644 -t "$pkgdir/usr/share/licenses/$pkgname" LICENSE
}
