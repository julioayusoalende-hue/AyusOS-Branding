# Maintainer: AyusOS
# Development packaging recipe. Run from an extracted source checkout.
pkgname=ayusos-branding
pkgver=0.1.0
pkgrel=2
pkgdesc='Personalización reversible de AyusOS para KDE Plasma 6'
arch=('any')
url='https://github.com/julioayusoalende-hue/AyusOS-Branding'
license=('GPL-3.0-or-later')
depends=('python>=3.10' 'pyside6' 'plasma-workspace' 'papirus-icon-theme')
optdepends=('noto-fonts: tipografía de AyusOS')
makedepends=()
checkdepends=()
source=()
sha256sums=()
check() {
  cd "$startdir"
  QT_QPA_PLATFORM=offscreen XDG_CACHE_HOME="$srcdir/cache" python -m unittest discover -s tests -v
}
package() {
  cd "$startdir"
  # Pure Python application: do not tie its path to a particular Python minor.
  # Each Arch derivative uses its own installed Python and PySide6 ABI.
  while IFS= read -r -d '' file; do
    install -Dm644 "$file" "$pkgdir/usr/lib/ayusos-branding/$file"
  done < <(find ayusos_branding -type f \( -name '*.py' -o -path 'ayusos_branding/assets/*' \) ! -path '*/__pycache__/*' -print0)
  install -Dm755 packaging/ayusos-branding "$pkgdir/usr/bin/ayusos-branding"
  install -Dm644 packaging/org.ayusos.branding.desktop "$pkgdir/usr/share/applications/org.ayusos.branding.desktop"
  install -Dm644 ayusos_branding/assets/ayusos-inicio.png "$pkgdir/usr/share/icons/hicolor/128x128/apps/org.ayusos.branding.png"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
