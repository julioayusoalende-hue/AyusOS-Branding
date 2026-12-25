# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import sys
from .core import Branding, BrandingError, COLLECTION
from . import __version__

def main():
    p=argparse.ArgumentParser(description="AyusOS Branding: identidad visual para Plasma 6")
    p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="action")
    sub.add_parser("estado",help="Comprueba compatibilidad y copia anterior.")
    apply=sub.add_parser("aplicar",help="Aplica opciones de apariencia a la cuenta actual.")
    apply.add_argument("--sin-tema",action="store_true")
    apply.add_argument("--sin-fondo",action="store_true")
    apply.add_argument("--panel",action="store_true")
    apply.add_argument("--ghostty",action="store_true")
    apply.add_argument("--fondo",choices=COLLECTION,default="cumbre-de-jade")
    apply.add_argument("--variante",choices=["claro","oscuro"],default="oscuro")
    apply.add_argument("--confirmar",action="store_true",required=True)
    ghostty=sub.add_parser("aplicar-ghostty",help="Aplica la paleta AyusOS sin cambiar Plasma.")
    ghostty.add_argument("--confirmar",action="store_true",required=True)
    icons=sub.add_parser("actualizar-iconos",help="Actualiza el tema AyusOS activo sin cambiar preferencias.")
    icons.add_argument("--confirmar",action="store_true",required=True)
    restore=sub.add_parser("restaurar",help="Restaura la copia anterior.")
    restore.add_argument("--exacta",action="store_true",help="Sustituye los archivos afectados; guarda copia previa.")
    restore.add_argument("--confirmar",action="store_true",required=True)
    args=p.parse_args()
    if args.action is None:
        from .gui import main as gui_main
        return gui_main()
    b=Branding()
    try:
        if args.action=="estado":
            b.session.compatible()
            print("Compatible; copia anterior: "+("sí" if b.journal() else "no"))
        elif args.action=="aplicar":
            print(b.apply(theme=not args.sin_tema,wallpaper=not args.sin_fondo,panel=args.panel,
                  slug=args.fondo,variant=args.variante,ghostty=args.ghostty))
        elif args.action=="aplicar-ghostty":
            print(b.apply_ghostty())
        elif args.action=="actualizar-iconos":
            print(b.update_icons())
        elif args.action=="restaurar":
            print(b.restore(exact=args.exacta))
        return 0
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        return 1
if __name__=="__main__":
    raise SystemExit(main())
