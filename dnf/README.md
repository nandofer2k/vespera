# Véspera: apariencia predeterminada v2

Corrección para Fedora KDE mutable con Plasma Login Manager, preparada el
19 de diciembre de 2026. Reutiliza los gráficos instalados o los de
`files/system` del repositorio `nandofer2k/vespera`, rama `edicion-dnf`.

## Prueba primero en la VM instalada

Descarga el ZIP dentro de la VM. Extrae su carpeta `dnf` en
`~/vespera-apariencia-v2` y ejecuta:

```bash
sudo python3 ~/vespera-apariencia-v2/dnf/corregir-escritorio.py
```

Esta corrección reutiliza los archivos en `/usr/share/vespera`, el esquema de
colores y el tema global ya instalados. No necesita clonar el repositorio.
Guarda copias de los archivos sustituidos y un manifiesto `archivos.json` en la
ruta de respaldo que imprime. Si falla, conserva el error: los cambios no forman
una transacción atómica. No reinicia ni ejecuta dracut.

1. Después de que termine, crea una cuenta estándar NUEVA en Ajustes → Usuarios.
2. Cierra sesión y entra en esa cuenta. Revisa desde el primer momento el fondo,
   panel claro, botones turquesa e icono de Véspera.
3. En Tema global, selecciona otro tema y después Véspera, incluyendo los colores
   en los componentes que quieras aplicar. No hace falta restablecer la disposición
   del escritorio. Los botones deben recuperar el turquesa sin elegir aparte el esquema.
4. Cambia manualmente fondo y colores; sal y vuelve a entrar. Debe conservarlos.

Para identificar el resultado en la cuenta de prueba:

```bash
kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage
kreadconfig6 --file plasmarc --group Theme --key name
kreadconfig6 --file kdeglobals --group General --key ColorScheme
```

Antes de personalizarla, se esperan `com.vespera.desktop`, `default` y
`vespera-claro`. La cuenta antigua no demuestra cómo arrancará un usuario nuevo:
sus preferencias guardadas tienen prioridad. No se editan archivos dentro de
`/home`; los valores de `/etc/xdg` sí pueden heredarse si no hay una elección local.

## Qué cambia

- El tema global contiene `contents/defaults` y `contents/colors`, con la paleta
  real incorporada. Evita depender de la conversión de nombres de esquemas que
  realiza el selector de temas globales de KDE.
- El estilo de Plasma es `default`, que utiliza la paleta elegida. El esquema
  inicial es `vespera-claro`, incluyendo todos sus valores, no solo el nombre.
- Se instala un paquete de fondo `Vespera`; el tema global lo define como fondo
  inicial. Plasma puede encontrarlo antes de mostrar el escritorio.
- El icono de Kickoff se configura mediante un script de creación del widget.
  No vuelve a imponerlo en cada inicio de sesión.
- Las cuentas nuevas llevan un marcador v2. El antiguo autostart deja de aplicar
  fondo, colores e icono a esas cuentas después de aparecer el escritorio.
  Se conserva el comportamiento v1 para las cuentas que ya tenían tareas pendientes.
- Plasma Setup tiene una copia del fondo exclusiva de su cuenta temporal
  `/run/plasma-setup`, creada por tmpfiles. Se prepara para las rutas `Next` que
  utiliza su interfaz. No reemplaza el fondo Fedora original del sistema.

El fondo del asistente de creación de cuenta queda pendiente de una prueba en
una instalación nueva. **No borres `/etc/plasma-setup-done` para probarlo**: eso
reactivaría la configuración inicial de una máquina ya instalada. La corrección
no cambia el inicio automático, PAM, contraseñas ni la selección del gestor de sesión.

## Integrar en la próxima ISO, después de la prueba

Conserva el ZIP también en la laptop de compilación. Desde la carpeta que contiene
la carpeta `dnf` extraída, copia únicamente los archivos de esta entrega al repo:

```bash
cp -a dnf/. ~/vespera-compilacion/vespera/dnf/
git -C ~/vespera-compilacion/vespera diff --check
git -C ~/vespera-compilacion/vespera diff --stat
```

El ZIP contiene los scripts de apariencia y la prueba de integración actualizada;
no reemplaza `compilar-iso.sh` ni `preparar-iso.py`. El preparador existente llama a
`instalar-apariencia.py`, por lo que usará estos valores al generar una NUEVA
carpeta de descripción. La carpeta `vespera-live-f45` y la ISO que ya existen no
se actualizan al copiar archivos al repo. No vuelvas a crear una ISO hasta validar
la cuenta de prueba y revisar el espacio libre.

Para instalar todo el branding desde el repositorio, se conserva el programa
`instalar-apariencia.py --repo RUTA`. Ese programa completo sí incluye Plymouth,
regenera initramfs y mantiene sus comprobaciones anteriores. Para la prueba de
esta corrección usa únicamente `corregir-escritorio.py`.

## Pruebas y límites

```bash
python3 dnf/test_apariencia.py
FEDORA_KIWI_TEST="$HOME/vespera-compilacion/fedora-kiwi" \
  VESPERA_DNF_TEST="$PWD/dnf" python3 dnf/iso/test_iso.py
```

La segunda orden se ejecuta desde el repositorio, que contiene los demás scripts
de ISO. Pasaron 8 pruebas de apariencia y 4 de integración con las definiciones
Fedora f45. Cubren paleta completa, recursos iniciales, conservación de preferencias
personales y ajustes de sesión, repetición de la corrección, cuentas v1/v2 e
integración de los archivos en la descripción KIWI.

Las imágenes usadas en las pruebas son sintéticas de 1×1 píxel. El instalador usa
siempre tus recursos reales; el esquema de prueba procede de tu repositorio.
No se ha ejecutado Plasma ni construido una ISO nueva en este entorno. Quedan
por verificar visualmente el primer escritorio, el cambio de tema y Plasma Setup.
La integración de Setup depende de las rutas de recursos de esa versión y debe
revisarse si KDE las cambia. La compatibilidad con cuentas ya personalizadas no
significa que vayamos a cambiarles automáticamente el tema.

Fuentes primarias consultadas:
- https://github.com/KDE/plasma-workspace/blob/master/lookandfeel/org.kde.breeze/contents/defaults
- https://github.com/KDE/plasma-workspace/blob/master/wallpapers/defaultwallpaper.cpp
- https://github.com/KDE/plasma-workspace/blob/master/libklookandfeel/klookandfeelmanager.cpp
- https://github.com/KDE/plasma-workspace/blob/master/shell/shellcorona.cpp
- https://github.com/KDE/plasma-setup/blob/master/src/qml/LandingComponent.qml
- https://github.com/KDE/plasma-setup/blob/master/files/plasma-setup-tmpfiles.conf.in
- https://develop.kde.org/docs/plasma/scripting/
