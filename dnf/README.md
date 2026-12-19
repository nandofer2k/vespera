# Apariencia de Véspera para Fedora KDE con DNF

Prototipo para `vespera-dnf-lab`, Fedora KDE mutable con Plasma Login Manager.
Coloca esta carpeta `dnf` dentro del repositorio `~/vespera-dnf`, en la rama
`edicion-dnf`. Reutiliza los recursos de `files/system` del repositorio; el ZIP
no contiene una segunda copia de las imágenes ni descarga nada al instalar.

## Qué instala

- Tema Plymouth existente de Véspera y configuración de arranque. Regenera
  con dracut los initramfs de los kernels instalados.
- Fondo del inicio de sesión de Plasma Login. Conserva las demás claves de
  `/etc/plasmalogin.conf` y no cambia autenticación, autologin o servicios.
- Tema de bienvenida KDE, instalando sus metadatos como `metadata.json`.
- Fondo del bloqueo (también al volver de suspensión) y bienvenida por defecto
  en `/etc/xdg`, con plantillas para cuentas nuevas en `/etc/skel`.
- Fondo de escritorio, colores, logo de Kickoff y Fastfetch al primer inicio
  de una cuenta nueva. Cada componente completado tiene su propio marcador.
- Se respetan las elecciones posteriores del usuario. Los componentes fallidos
  se reintentan; no se vuelven a aplicar los que ya terminaron.

Las cuentas existentes no se inscriben automáticamente en el asistente de primer
inicio. El comando `--aplicar` permite inscribir la cuenta de prueba. Los valores
globales de `/etc/xdg` pueden ser heredados por cuentas que no tengan preferencias
propias para esas claves. El asistente preserva un Fastfetch personal existente.

## Probar en la VM

Primero, desde una terminal de tu sesión KDE:

```bash
cd ~/vespera-dnf
sudo python3 dnf/instalar-apariencia.py --check
```

Si la comprobación termina correctamente:

```bash
sudo python3 dnf/instalar-apariencia.py
```

Espera a ver «Instalación terminada». Si dracut u otro paso falla, no reinicies:
conserva el mensaje de error para revisarlo. La instalación guarda las versiones
anteriores de los archivos modificados en la ruta que imprime. No es una
transacción atómica: un fallo intermedio puede dejar una instalación parcial.

Aplica los ajustes de la cuenta actual SIN sudo:

```bash
/usr/libexec/vespera-primer-inicio --aplicar
```

Comprueba la bienvenida en una ventana de prueba:

```bash
ksplashqml --test --window com.vespera.desktop
```

Guarda el trabajo y reinicia la VM para comprobar Plymouth y el inicio de sesión.
Bloquea la sesión con Meta+L para comprobar su fondo. El script no desactiva ni
modifica el bloqueo automático o la solicitud de contraseña.

## Prueba de usuarios nuevos

1. Crea una cuenta estándar desde Preferencias del sistema → Usuarios.
2. Inicia sesión en ella: revisa fondo, colores, icono, Fastfetch, bloqueo y
   bienvenida. Las plantillas deben estar instaladas antes de crear la cuenta.
3. Cambia manualmente fondo, esquema de colores e icono del lanzador.
4. Cierra sesión y vuelve a entrar. Sus elecciones deben conservarse.
5. Si algo no se aplica, consulta `journalctl --user -b --no-pager` y busca
   `vespera-primer-inicio`. No borres los marcadores de componentes completados
   para reintentar un componente fallido.

Los marcadores están en `${XDG_STATE_HOME:-$HOME/.local/state}/vespera/apariencia`.
La copia de las configuraciones personales previas está en su subcarpeta
`respaldo`. No se copian contraseñas, sesiones o cuentas.

## Reproducibilidad y futura ISO

Estos archivos preparan el sistema; **no generan una ISO ni cambian el workflow
Atomic actual**. Modificar una VM no modifica automáticamente la próxima ISO.
Tras validar el resultado, la construcción de la edición con DNF deberá instalar
estos recursos y dependencias antes de crear las cuentas y generar su initramfs.
Una opción posterior es empaquetarlos en un RPM de branding.

Para inspeccionar qué se instalaría sin tocar el sistema, usa un directorio
inexistente o vacío:

```bash
python3 dnf/instalar-apariencia.py --destdir /tmp/vespera-apariencia-stage
```

Ese árbol es una preparación de archivos, no una imagen arrancable. Sus copias
de respaldo/estado de instalación no deben incluirse en una ISO final; tampoco
deben copiarse los marcadores `.hecho` ni el perfil personal del usuario de prueba.

## Requisitos y límites

- Python 3, Plasma 6, Plasma Login Manager, las herramientas
  `kwriteconfig6`, `plasma-apply-colorscheme`, `plasma-apply-wallpaperimage`,
  `gdbus`, `dracut`, `restorecon` y el paquete `plymouth-plugin-script`.
- El icono automático está implementado para el lanzador estándar Kickoff;
  otros lanzadores necesitan su configuración correspondiente.
- El tema Plymouth heredado solamente contiene la animación. No implementa
  un diálogo para contraseñas de discos cifrados ni progreso de actualizaciones.
  El instalador rechaza una raíz sobre LUKS para no ocultar su solicitud.
  Hay que completar y probar esos estados antes de publicar una ISO general.
- No configura GRUB, el aspecto del instalador, iconos completos, fuentes,
  sonidos, nombre del sistema ni drivers. Esos cambios pertenecen a pasos distintos.
- Los permisos/etiquetas de SELinux de los archivos instalados se restauran.
- No se reinicia automáticamente el gestor de inicio de sesión ni el equipo.

## Validación del código

```bash
python3 dnf/test_apariencia.py
```

Las pruebas cubren conservar otras claves de configuración, el respaldo de
archivos, la instalación de metadatos, la repetición de la instalación, cuentas
no inscritas, aplicación única y reintentos por componente, conservación de
Fastfetch personal y destinos de prueba con enlaces fuera del directorio.
No sustituyen la prueba gráfica y de arranque en Fedora: aquí no se ha ejecutado
Plasma ni dracut sobre tu VM.

Fuentes consultadas:
- https://github.com/nandofer2k/vespera
- https://github.com/KDE/plasma-login-manager/blob/master/README.md
- https://develop.kde.org/docs/plasma/scripting/
- https://github.com/KDE/plasma-desktop/blob/master/applets/kickoff/main.xml
- https://github.com/KDE/plasma-workspace/blob/master/ksplash/ksplashqml/splashwindow.cpp
- https://fedoramagazine.org/howto-change-the-plymouth-theme/
