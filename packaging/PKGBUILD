# Maintainer: AyusOS
# Development packaging recipe. Run from an extracted source checkout.
pkgname=ayusos-branding
pkgver=0.1.0
pkgrel=1
pkgdesc='Personalización reversible de AyusOS para KDE Plasma 6'
arch=('any')
url='https://github.com/julioayusoalende-hue/AyusOS-Linux'
license=('GPL-3.0-or-later')
depends=('python' 'pyside6' 'plasma-workspace' 'papirus-icon-theme')
optdepends=('noto-fonts: tipografía de AyusOS')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
checkdepends=()
source=()
sha256sums=()
build() {
  cd "$startdir"
  python -m build --wheel --no-isolation --outdir "$srcdir/dist"
}
check() {
  cd "$startdir"
  QT_QPA_PLATFORM=offscreen XDG_CACHE_HOME="$srcdir/cache" python -m unittest discover -s tests -v
}
package() {
  cd "$startdir"
  python -m installer --destdir="$pkgdir" "$srcdir"/dist/ayusos_branding-*.whl
  install -Dm644 packaging/org.ayusos.branding.desktop "$pkgdir/usr/share/applications/org.ayusos.branding.desktop"
  install -Dm644 ayusos_branding/assets/ayusos-inicio.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/org.ayusos.branding.png"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
