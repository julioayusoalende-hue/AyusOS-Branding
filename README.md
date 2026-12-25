# AyusOS Branding

**Tu distribución, con la identidad visual de AyusOS.**

Aplicación independiente en español para personalizar KDE Plasma 6 en Arch Linux y sus distribuciones derivadas. No instala AyusOS, no sustituye el sistema operativo ni transforma sus repositorios. Reutiliza el aspecto de AyusOS Rolling, conservando el trabajo y la configuración de la distribución anfitriona.

> **0.1.2 · candidato de desarrollo, no estable.** La nueva revisión aplica los componentes visuales por separado, sin sustituir el tema global anfitrión ni regenerar los valores de KDE. Utiliza el propio acento del esquema de AyusOS y registra la huella exacta del archivo de colores que aplica. La corrección aún requiere repetir las pruebas reales. En la revisión previa 0.1.0, las pruebas automatizadas realizan cambios reales sobre una configuración de usuario desechable y utilizan una sesión simulada de Plasma. El recorrido gráfico aplica y restaura esos archivos con Qt real. El empaquetado con makepkg también ha superado las 23 pruebas en Arch. El paquete experimental 0.1.0-1 se ha validado también en una instalación limpia de Arch con KDE Plasma 6.8.4 y Wayland: aplicación y restauración gráficas correctas, con paneles existentes conservados y sin cambios en el inventario de paquetes, pacman.conf ni os-release. La revisión 0.1.0-2 separó el empaquetado de la versión menor de Python y volvió a superar la aplicación y restauración en Arch. La 0.1.1 añade una recuperación acotada del límite de reinicios de Plasma, conservando la apariencia restaurada ante fallos; evita solapar paneles secundarios y protege recursos personalizados en futuras actualizaciones. La 0.1.1 ha superado 29 pruebas automatizadas y una nueva VM Arch real, incluida la recuperación por terminal tras interrumpir deliberadamente el proceso. Manjaro KDE también ha superado aplicación y restauración en una VM derivada de su ISO oficial; CachyOS y EndeavourOS también han superado ambas pruebas en máquinas virtuales derivadas de ISO oficiales verificadas. Continúa la prueba de persistencia después de reiniciar; no se recomienda usarla en un escritorio de trabajo sin probarla primero en una VM.

![Interfaz del prototipo](docs/preview.png)

## Funciones

- Tema de AyusOS: colores, estilo Breeze, iconos Papirus con detalles teal (si los aporta el paquete instalado), bordes de ventana y tipografía Noto cuando está disponible.
- Doce parejas de fondos de Rolling en resolución original, con vista previa y selección de la variante clara u oscura.
- Panel opcional: flotante, parte inferior, grosor de AyusOS y menú con icono propio cuando se selecciona también el tema. El candidato 0.1.1 selecciona un panel principal por pantalla y conserva los paneles secundarios. **Conserva** los widgets, lanzadores, actividades y pantallas del usuario; no reemplaza el escritorio completo.
- Paleta de Ghostty disponible con un nombre independiente, sin cambiar la configuración de la terminal.
- Copia previa y restauración en tres vías. Se conservan los cambios posteriores no relacionados, y los conflictos se muestran antes de sustituir la copia exacta.
- Todas las operaciones de apariencia funcionan sin privilegios y quedan limitadas a la cuenta actual. No modifica `/etc`, `/usr`, repositorios, paquetes, gestor de arranque, kernel, archivos personales ni identidad de la distribución.

## Requisitos para probar en una VM

KDE Plasma 6 en una sesión de usuario basada en Arch con el servicio de Plasma administrado por systemd en ejecución; Python 3.10 o posterior, PySide6 (paquete `pyside6` en Arch) y Papirus para la opción de tema. En instalaciones que no cumplen los requisitos la aplicación permite contemplar la galería, pero rechaza cambios para proteger la configuración.

1. Extrae el directorio fuente con sus recursos. Si usas un clon del repositorio, ejecuta primero `python tools/fetch_assets.py`; recupera los archivos originales de una revisión fijada y comprueba su integridad.
2. En la VM instala las dependencias desde el gestor de software de la propia distribución (no las instala la aplicación).
3. Desde el directorio del proyecto, ejecuta:

```bash
python -m ayusos_branding
```

El paquete de prueba se puede construir desde el código fuente con la receta `packaging/PKGBUILD`: copiarla al directorio del proyecto como `PKGBUILD` y ejecutar `makepkg` como usuario, no como root. La revisión actual ha superado 29 pruebas y generado el [paquete experimental 0.1.1-1 en Arch](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51793948612/artifacts/17851619429). No se ofrece aún un paquete firmado ni una versión estable.

## Seguridad y recuperación

Antes de escribir preferencias, la aplicación comprueba la sesión y el formato de los archivos, instala recursos visuales bajo nombres propios en las rutas de usuario, toma el bloqueo exclusivo de la operación, detiene Plasma para evitar escrituras concurrentes, guarda un registro con las copias anteriores y aplica cambios a un conjunto fijo de archivos.

Las copias se guardan bajo `$XDG_STATE_HOME/ayusos-branding` (por defecto, `~/.local/state/ayusos-branding`). Si se detectan configuraciones enlazadas, rutas fuera de la carpeta personal, recursos distintos con el mismo nombre o claves protegidas, se cancela la operación. Si se interrumpe durante un cambio, la copia se conserva para poder recuperar la apariencia.

**Restaurar aspecto anterior** deshace los valores que cambió la aplicación y conserva los cambios no relacionados. Si hay un conflicto se ofrece la restauración exacta únicamente tras una confirmación adicional, conservando también una copia de los archivos actuales. Los recursos visuales quedan disponibles e inactivos después de restaurar; no se eliminan archivos del usuario. En la primera versión se restaura antes de aplicar una segunda apariencia para no perder la copia original.

Para recuperar desde una terminal de Plasma, en la VM:

```bash
python -m ayusos_branding restaurar --confirmar
```

Usa `--exacta` únicamente si conoces la diferencia y deseas recuperar la copia completa de los archivos de apariencia afectados. No ejecutes estas operaciones como root.

## Pruebas y próximos pasos

```bash
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

El laboratorio de Qt hace clic en aplicar, restaurar y cancelar; no toca el escritorio real. **Primera validación real superada (25 de diciembre de 2026):** [laboratorio de Arch Linux con KDE Plasma 6.8.4, Wayland](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51789159468) con el paquete experimental exacto 0.1.0-1. La interfaz aplicó el aspecto AyusOS y lo restauró correctamente; se comprobó que los paneles existentes se conservaron y que el inventario de paquetes, pacman.conf y os-release permanecieron inalterados. [Capturas y registros del laboratorio](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51789159468/artifacts/17850496296).

**Validación de recuperación de 0.1.1 (25/12):** [aplicación, restauración y recuperación real tras una interrupción deliberada en Arch 6.8.4 Wayland](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51794483101/artifacts/17852760088). El paquete exacto 0.1.1-1 se verificó con SHA-256 `84f6cffe8e4cca195cae59f07f6f169413856b526dac94448355b46df472efe3`.

**Manjaro KDE 27.1 (25/12):** [aplicación y restauración reales en una VM derivada de su ISO oficial verificada](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51796449694/artifacts/17853432329), con la misma versión 0.1.1-1, KDE Wayland y sin cambios en el inventario de paquetes, pacman.conf ni os-release. No es una instalación Calamares.

**CachyOS (25/12):** [aplicación y restauración reales en una VM derivada de su ISO oficial verificada](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51796697466/artifacts/17853222452); paquete 0.1.1-1 con KDE Wayland y configuración de sistema intacta. No es una instalación Calamares.

**EndeavourOS (25/12):** [aplicación y restauración en VM derivada de su ISO oficial verificada](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51798701425/artifacts/17854241128), versión 0.1.1-1 con KDE Wayland y configuración de sistema intacta. No es una instalación Calamares.

**Candidato verificable:** [paquete exacto, fuentes completas y SHA256SUMS](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51797479958/artifacts/17853585858). La reconstrucción a partir de las fuentes completas superó 29 pruebas y produjo un contenido instalado idéntico al binario probado. Se conserva el binario exacto, no se afirma igualdad byte a byte de los archivos de paquete reconstruidos.

Se ha verificado el panel secundario real durante la aplicación. La prueba de persistencia de 0.1.1 confirmó el esquema real tras reiniciar, pero KDE regeneró colores derivados y provocó un conflicto al restaurar. La nueva revisión 0.1.2 evita sustituir el tema global y aplica la paleta completa de AyusOS con su propio acento, pendiente de revalidación. Queda por verificar el entorno de varios monitores reales. Las sesiones X11 no se anuncian como verificadas. No se afirma todavía compatibilidad universal ni se ha publicado una versión estable.

Futuras versiones podrán añadir restauración de paneles completos como opción separada, adaptación a GNOME y Xfce y actualizaciones de recursos sin afectar al sistema anfitrión. La integración con AyusOS Software es un proyecto aparte.

## Origen, recursos y licencias

Los recursos visuales proceden del repositorio de AyusOS Linux, revisión [a6930227](https://github.com/julioayusoalende-hue/AyusOS-Linux/tree/a6930227824adbe62e987452a10f3b6b26b524f2), y se verifican con el manifiesto SHA-256 incluido. La aplicación es GPL-3.0-o-posterior. El esquema de colores conserva los créditos SPDX y su licencia LGPL-2.0-o-posterior. Papirus sigue siendo una dependencia separada del sistema, con su autoría y licencia originales. Consulte [LICENSE](LICENSE) y [THIRD-PARTY.md](THIRD-PARTY.md).

[Web oficial de AyusOS](https://ayusos-linux.transparentjet17.chatgpt.site) · [AyusOS Rolling](https://github.com/julioayusoalende-hue/AyusOS-Rolling) · [Wiki](https://github.com/julioayusoalende-hue/AyusOS-Linux/wiki)
