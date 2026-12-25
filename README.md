# AyusOS Branding

**Tu distribución, con la identidad visual de AyusOS.**

Aplicación independiente en español para personalizar KDE Plasma 6 en Arch Linux y distribuciones derivadas. No instala AyusOS, no sustituye tu sistema operativo ni transforma sus repositorios. Aplica la apariencia de AyusOS Rolling conservando el trabajo y la configuración del sistema anfitrión.

> **0.1.4 · versión estable, publicada el 25/12/2026.** La opción de Ghostty activa automáticamente la paleta AyusOS y permite restaurar los ajustes previos. 41 pruebas y una VM Arch con Plasma 6 confirman aplicación, recarga sin cerrar terminales, persistencia tras reiniciar y restauración. Se mantienen las correcciones de iconos de 0.1.3. La base 0.1.2 también fue validada en CachyOS, Manjaro y EndeavourOS.

![Interfaz de AyusOS Branding](docs/preview.png)

## ¿Qué puedes cambiar?

- Colores y estilo Breeze de AyusOS, ventanas, fuentes Noto si están disponibles e iconos Papirus con detalles teal.
- Doce parejas de fondos de Rolling en resolución original, con vista previa y variantes claras y oscuras.
- Panel inferior flotante opcional, con grosor de AyusOS y menú con icono propio cuando se selecciona también el tema. Se mantienen los widgets, lanzadores, actividades y paneles secundarios.
- Paleta de Ghostty: activación automática y reversible, conservando las demás preferencias.
- Copia previa y restauración: los cambios posteriores no relacionados se conservan; los conflictos se muestran antes de sustituir la copia exacta.

La aplicación ajusta componentes visuales individuales. **No sustituye el tema global de la distribución** ni modifica sus valores de configuración predeterminados. La paleta conserva su propio acento teal y los colores originales; el recurso del tema visual queda disponible por separado. AyusOS Branding no cambia `/etc`, `/usr`, repositorios, paquetes, gestor de arranque, kernel, archivos personales ni identidad de la distribución al aplicar o restaurar.

### Corrección de iconos en 0.1.3

Se añade una cobertura explícita de carpetas normales, carpeta personal, carpetas abiertas y el icono de Dolphin con la paleta teal. Si ya aplicaste AyusOS Branding, pulsa **Actualizar iconos** sin restaurar la apariencia: se conservan la configuración, los fondos, el panel y la copia original. Cierra y vuelve a iniciar sesión si las aplicaciones todavía muestran iconos en caché.

## Requisitos y compatibilidad

KDE Plasma 6 en una sesión de usuario basada en Arch con el servicio de Plasma administrado por systemd en ejecución; Python 3.10 o posterior, PySide6 (paquete `pyside6`) y Papirus. El paquete utiliza el Python propio de cada distribución. Si no se cumplen los requisitos, permite contemplar la galería pero rechaza cambios para proteger la configuración.

Las cuatro distribuciones se han probado en máquinas virtuales con Wayland. CachyOS, Manjaro y EndeavourOS se prepararon con sus respectivas ISO oficiales verificadas y repositorios propios: no se afirma que fueran instalaciones realizadas por Calamares. No se han certificado todavía todas las combinaciones de hardware, varios monitores reales ni sesiones X11; se recomienda una prueba previa en VM si tu configuración es especial. GNOME y Xfce quedan para futuras versiones.

## Descargar y probar

La [versión estable 0.1.4](https://github.com/julioayusoalende-hue/AyusOS-Branding/releases/tag/v0.1.4) está disponible en GitHub Releases. Se ha comprobado que los tres archivos descargados públicamente son idénticos a los del candidato validado.

- [Descargar paquete Arch 0.1.4-1](https://github.com/julioayusoalende-hue/AyusOS-Branding/releases/download/v0.1.4/ayusos-branding-0.1.4-1-any.pkg.tar.zst)
- [Descargar fuentes completas](https://github.com/julioayusoalende-hue/AyusOS-Branding/releases/download/v0.1.4/ayusos-branding-0.1.4-fuentes.tar.gz)
- [Descargar SHA256SUMS](https://github.com/julioayusoalende-hue/AyusOS-Branding/releases/download/v0.1.4/SHA256SUMS)

1. Mantén tu distribución actualizada con su gestor de software habitual.
2. Descarga el paquete y comprueba su SHA-256. Si descargaste los dos archivos y SHA256SUMS, ejecuta `sha256sum -c SHA256SUMS`. El paquete `ayusos-branding-0.1.4-1-any.pkg.tar.zst` debe coincidir con `d4cdd5b532b80312ac58e08507d72f8407a302e0600df9c711ed40b0b00cb261`. No desactives la política de firmas de tu distribución para instalarlo.
3. Acude al gestor de paquetes local de tu distribución o, desde el directorio de descarga, ejecuta:

```bash
sudo pacman -U ./ayusos-branding-0.1.4-1-any.pkg.tar.zst
```

El paquete es local y no se distribuye mediante un repositorio firmado. La comprobación de SHA-256 confirma su integridad, no sustituye la firma del distribuidor. Después, abre **AyusOS Branding** desde el menú de aplicaciones. Si ya tienes el aspecto AyusOS aplicado, pulsa **Aplicar Ghostty** para activar la paleta sin volver a aplicar Plasma. Si aún utilizas los iconos anteriores de 0.1.2, pulsa también **Actualizar iconos** y cierra y vuelve a iniciar sesión. Si es tu primera instalación, selecciona solo los componentes que quieras, aplica y confirma. Para volver a tu configuración anterior, utiliza **Restaurar aspecto anterior**.

Para construir desde las fuentes completas:

```bash
makepkg
```

Ejecuta `makepkg` como usuario, no como root. Si partes de un clon del repositorio en lugar del archivo de fuentes completo, ejecuta primero `python tools/fetch_assets.py`; recupera los archivos originales de una revisión fijada y comprueba su integridad. Instala las dependencias desde el gestor de software de tu propia distribución.

### Paleta de Ghostty

Marca la opción de Ghostty al aplicar la apariencia, o pulsa **Aplicar Ghostty** si ya tienes el aspecto de AyusOS aplicado. Se añade sólo una inclusión de la paleta AyusOS al archivo Ghostty activo, conservando las demás preferencias. Si Ghostty está administrado por su servicio de usuario y está abierto, se solicita una recarga sin cerrar terminales. De lo contrario puedes recargar con `Ctrl+Mayús+,`. **Restaurar aspecto anterior** retira el bloque propio y recupera la configuración previa, conservando cambios ajenos.

## Seguridad y recuperación

Antes de escribir preferencias, la aplicación comprueba la sesión y el formato de los archivos, instala recursos visuales bajo nombres propios en las rutas de usuario, toma el bloqueo exclusivo de la operación, detiene Plasma para evitar escrituras concurrentes, guarda un registro con las copias anteriores y aplica cambios a un conjunto fijo de archivos.

Las copias se guardan bajo `$XDG_STATE_HOME/ayusos-branding` (por defecto, `~/.local/state/ayusos-branding`). Si se detectan configuraciones enlazadas, rutas fuera de la carpeta personal, recursos distintos con el mismo nombre o claves protegidas, se cancela la operación. Si se interrumpe durante un cambio, la copia se conserva.

**Restaurar aspecto anterior** deshace los valores que cambió la aplicación y conserva los cambios no relacionados. Si hay un conflicto se ofrece la restauración exacta únicamente tras una confirmación adicional, conservando también una copia de los archivos actuales. Los recursos visuales quedan disponibles e inactivos después de restaurar; no se eliminan archivos del usuario. Restaura antes de aplicar una segunda apariencia para no perder la copia original. Antes de desinstalar el paquete, restaura la apariencia si ya no quieres usarla.

Para recuperar desde una terminal de tu sesión de usuario:

```bash
ayusos-branding restaurar --confirmar
```

Usa `--exacta` únicamente si conoces la diferencia y deseas recuperar la copia completa de los archivos de apariencia afectados. No ejecutes estas operaciones como root.

## Validación de 0.1.4

| Prueba | Resultado |
| --- | --- |
| 41 pruebas, Ghostty real y restauración de la paleta | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51849631736) |
| VM real Arch Plasma: aplicación gráfica, recarga sin cerrar, dos reinicios y restauración | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51850093665/artifacts/17872783978) |
| Reconstrucción de fuentes completas y contenido instalado idéntico | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51852936827/artifacts/17875130694) |
| Publicación y descarga pública verificada | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51853284560) |

SHA-256 de las fuentes completas 0.1.4: `b55179e36f09fecb71fd5b1d718c01d87ecf5836682fbea523b8719387d4a52c`.

## Validación de 0.1.3

| Prueba | Resultado |
| --- | --- |
| 33 pruebas automatizadas, paquete y 30 recursos | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51836548510) |
| Migración real 0.1.2 → 0.1.3, siete iconos teal en tamaños 32/48/64, Dolphin, dos reinicios y restauración | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51837416739/artifacts/17868801277) |
| Reconstrucción de fuentes completas y contenido instalado idéntico | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51838099185/artifacts/17868633359) |
| Publicación y descarga pública verificada | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51838464143) |

SHA-256 de las fuentes completas 0.1.3: `9b83fa378ffa30809d0c520e0debfba7799fa387b5c0a70b14878ca66f46ea5f`.

## Validación de 0.1.2

| Prueba | Resultado |
| --- | --- |
| 29 pruebas de núcleo e interfaz Qt, paquete y 30 recursos | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51802169563) |
| Arch Linux: aplicación, restauración y recuperación por terminal tras interrupción | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51803473675/artifacts/17856240552) |
| CachyOS: aplicación y restauración | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51803473675/artifacts/17856077725) |
| Manjaro: aplicación y restauración | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51803473675/artifacts/17854994250) |
| EndeavourOS: aplicación y restauración | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51803473675/artifacts/17856335437) |
| Dos reinicios reales: persistencia, panel secundario y restauración preservando ajustes ajenos | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51802613529/artifacts/17854853683) |
| Reconstrucción desde fuentes completas: 29 pruebas y contenido instalado idéntico | [Correcto](https://github.com/julioayusoalende-hue/AyusOS-Branding/actions/runs/51803501242/artifacts/17855991381) |

La reconstrucción reproduce el contenido instalado; los metadatos de compilación pueden diferir. La publicación conserva el binario exacto probado y las descargas públicas se han verificado con SHA-256. SHA-256 de las fuentes completas: `fe0ebb3bd364be2bd189c4ec36fd958ff5e99c23724459eb548bb003ac868948`.

## Origen, recursos y licencias

Los recursos visuales proceden del repositorio de AyusOS Linux, revisión [a6930227](https://github.com/julioayusoalende-hue/AyusOS-Linux/tree/a6930227824adbe62e987452a10f3b6b26b524f2), y se verifican con el manifiesto SHA-256 incluido. La aplicación es GPL-3.0-o-posterior. El esquema de colores conserva los créditos SPDX y su licencia LGPL-2.0-o-posterior. Papirus sigue siendo una dependencia separada del sistema, con su autoría y licencia originales. Consulte [LICENSE](LICENSE) y [THIRD-PARTY.md](THIRD-PARTY.md).

[Web oficial de AyusOS](https://ayusos-linux.transparentjet17.chatgpt.site) · [AyusOS Rolling](https://github.com/julioayusoalende-hue/AyusOS-Rolling) · [Wiki](https://github.com/julioayusoalende-hue/AyusOS-Linux/wiki)
