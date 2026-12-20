# Véspera: corrección de Plasma Setup v3

Para Fedora 45 KDE mutable. Complementa apariencia v2; no convierte Atomic.

## Resultado confirmado y límite

El usuario comprobó en su VM instalada que Plasma Setup muestra el fondo de
Véspera con el paquete privado Default en JPEG XL. También verificó que la
cuenta plasma-setup puede leer la copia creada por tmpfiles. Falta comprobar
el primer arranque de una instalación nueva hecha con esta corrección.

## Qué cambia

- dnf/instalar-apariencia.py genera fondo-setup.jxl desde el PNG original con
  cjxl, sin pérdida, esfuerzo 3 y un hilo. No cambia el PNG del escritorio.
- Proporciona cuatro rutas Default/*.jxl (claro/oscuro y horizontal/vertical).
- Declara los siete directorios padres con propietario plasma-setup para evitar
  el error «Detected unsafe path transition».
- Escribe la regla en /usr/lib/tmpfiles.d/vespera-plasma-setup.conf para las
  imágenes nuevas. No modifica autologin ni /etc/plasma-setup-done.
- Usa el preparador de ISO existente, que llama al instalador actualizado.
  Una definición ya generada NO se actualiza sola: se debe generar otra.

## Aplicar en la laptop anfitriona

Descarga vespera-plasma-setup-v3.zip en la carpeta Descargas de la laptop,
no dentro de la VM. Conserva el repositorio y los recursos actuales.

```bash
sudo dnf install libjxl-utils
cd ~/vespera-compilacion/vespera
cp -a -- dnf "$HOME/vespera-compilacion/respaldo-dnf-$(date +%Y%m%d-%H%M%S)"
unzip -o "$(xdg-user-dir DOWNLOAD)/vespera-plasma-setup-v3.zip" -d "$PWD"
python3 dnf/iso/preparar-iso.py   --fedora "$HOME/vespera-compilacion/fedora-kiwi"   --vespera "$PWD"   --salida "$HOME/vespera-compilacion/vespera-live-f45-v3"
```

La preparación se ejecuta SIN sudo y debe terminar con «Definición preparada».
Si el directorio v3 ya existe, el preparador se detendrá: no borres resultados
para forzar el comando. Este paso no compila la ISO ni instala la apariencia
sobre tu Fedora anfitrión. La conversión tarda mucho menos que comprimir la ISO.

Comprobación opcional del resultado:

```bash
cat ~/vespera-compilacion/vespera-live-f45-v3/root/usr/lib/tmpfiles.d/vespera-plasma-setup.conf
ls -lh ~/vespera-compilacion/vespera-live-f45-v3/root/usr/share/vespera/fondo-setup.jxl
```

Este paquete no cambia el script de compilación. Mantener para la próxima
compilación la configuración de EROFS de un hilo que evitó el OOM anterior.
Revisar el espacio disponible antes de compilar.

## VM ya corregida

No es necesario repetir en esa VM la corrección manual. Su regla de /etc tiene
prioridad sobre la de /usr/lib con el mismo nombre; ambas usarán las mismas rutas.
La prueba temporal de la bienvenida no modifica el primer arranque de la ISO.

## Validación automatizada

Pasaron 10 pruebas de apariencia y 4 de integración con las definiciones Fedora
45 disponibles en el entorno de trabajo. Las pruebas simulan la salida del
codificador para comprobar las rutas, permisos declarados, argumentos, errores
y conservación de las preferencias. No validan el códec, SELinux en ejecución
ni el primer arranque de una nueva ISO. El entorno de pruebas no tiene cjxl;
la preparación en tu laptop realiza la conversión real antes de generar la ISO.

```bash
python3 dnf/test_apariencia.py
FEDORA_KIWI_TEST="$HOME/vespera-compilacion/fedora-kiwi" python3 dnf/iso/test_iso.py
```

## Fuentes consultadas

- https://src.fedoraproject.org/rpms/plasma-setup/raw/f45/f/plasma-setup-load-default-wallpaper.patch
- https://github.com/KDE/plasma-setup/blob/v6.8.4/src/qml/LandingComponent.qml
- https://www.freedesktop.org/software/systemd/man/latest/tmpfiles.d.html
- https://github.com/libjxl/libjxl/blob/v0.11.2/tools/cjxl_main.cc
