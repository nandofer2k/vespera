# Véspera KDE DNF — primera ISO de prueba, Fedora 45 x86_64

Este paquete agrega `dnf/iso/` al repositorio Véspera. Usa las definiciones oficiales de Fedora f45 y los recursos de `edicion-dnf`. No contiene una ISO ya compilada.

## Corrección v2 para el fallo del primer intento

El primer intento falló antes de aplicar el overlay/config.sh, al resolver paquetes:

- `plymouth-theme-bgrt` no es el nombre de un paquete Fedora. Se sustituye por `plymouth-theme-spinner`, que incluye `/usr/share/plymouth/themes/bgrt/bgrt.plymouth`. El tema activo de la prueba continúa siendo Véspera.
- `digikam`, `k3b`, `krusader` y `ktorrent` llegaban solicitados por los grupos KDE y, al mismo tiempo, estaban excluidos. Esta revisión permite instalar esas cuatro aplicaciones. Conserva las demás exclusiones; no usa `--skip-unavailable` ni `--skip-broken`.

Descomprime la versión actual del ZIP dentro de tu clon Véspera, reemplazando sólo los archivos de `dnf/iso/`. Para corregir la definición **ya preparada**:

```bash
python3 ~/vespera-compilacion/vespera/dnf/iso/corregir-paquetes.py \
  ~/vespera-compilacion/vespera-live-f45
```

Este comando no necesita sudo. Respalda los XML anteriores y modifica únicamente la definición y su manifiesto. Se puede repetir: si ya está corregida, no vuelve a cambiarla. El clon oficial `fedora-kiwi` y el árbol de construcción fallido se conservan.

Revisa el espacio disponible antes del siguiente intento:

```bash
df -h ~/vespera-compilacion
```

Para reintentar usa un destino nuevo:

```bash
bash ~/vespera-compilacion/vespera/dnf/iso/compilar-iso.sh \
  ~/vespera-compilacion/vespera-live-f45 \
  ~/vespera-compilacion/resultado-f45-02
```

El registro nuevo será `resultado-f45-02.log`. No se limpia la caché compartida de KIWI; podrá reutilizar los paquetes que sigan almacenados. Se repite la preparación en un árbol limpio, en lugar de reutilizar el sistema parcialmente preparado con `--allow-existing-root`. No borres por tu cuenta árboles de construcción que pudieran contener montajes.

La revisión pasó cuatro pruebas de preparación/reparación y validación de esquema con KIWI 11.1.31. Eso no sustituye la resolución completa de paquetes ni la prueba de arranque de la ISO.

Fuente del paquete Fedora: https://packages.fedoraproject.org/pkgs/plymouth/plymouth-theme-spinner/fedora-45.html

## Qué integra

- Live KDE con Anaconda, usando `KDE-Desktop-Live`.
- DNF y repositorios Fedora 45; conserva `ID=fedora`, la versión y la identidad de edición de Fedora para esta primera prueba. El nombre de la ISO y el menú de arranque son Véspera; algunos textos del instalador y de Fastfetch seguirán diciendo Fedora.
- Fondo, colores, icono del lanzador, Fastfetch, bienvenida KDE, fondo de bloqueo y Plasma Login Manager, mediante el instalador de apariencia ya probado.
- Aplicación por usuario una sola vez, sin copiar su carpeta personal. No se incorporan los marcadores de componentes ya aplicados en la VM.
- Plymouth Véspera. **Este tema todavía no implementa un diálogo de contraseña: la primera instalación de prueba debe hacerse en un disco virtual sin cifrado.** Para una prueba con disco cifrado, prepara otra definición con `--plymouth bgrt`, que selecciona el tema estándar Fedora. Esa instalación también debe verificarse en VM.

No incluye todavía el migrador, asistentes de IA, selección de drivers ni optimizaciones de gaming. Tampoco publica nada en GitHub ni modifica la rama Atomic.

## Preparación en la laptop anfitriona

Cierra las máquinas virtuales para liberar RAM. Usa la carpeta de compilación de la laptop, no el sistema dentro de Boxes. Los 36 GB libres son un punto de partida, no una garantía: KDE, los RPM, el árbol de trabajo y la ISO pueden necesitar más. No borres los discos de Boxes para hacer espacio.

Descomprime este ZIP **dentro de** `~/vespera-compilacion/vespera`. Debe existir:

```
~/vespera-compilacion/vespera/dnf/iso/preparar-iso.py
```

Instala los requisitos de construcción siguiendo la recomendación del README de Fedora KIWI. `kiwi-systemdeps` puede incorporar bastantes dependencias:

```bash
sudo dnf install kiwi-cli kiwi-systemdeps distribution-gpg-keys
```

Si termina correctamente, prepara una copia nueva, SIN sudo:

```bash
python3 ~/vespera-compilacion/vespera/dnf/iso/preparar-iso.py \
  --fedora ~/vespera-compilacion/fedora-kiwi \
  --vespera ~/vespera-compilacion/vespera \
  --salida ~/vespera-compilacion/vespera-live-f45
```

Este paso conserva los repositorios de origen. Copia las definiciones, toma únicamente los recursos enumerados por `dnf/instalar-apariencia.py`, configura los paquetes y prepara el directorio `root/` de KIWI. No instala la apariencia en la laptop ni llama a dracut en ella. El archivo `comprobar-imagen.sh` es un fragmento para el chroot de KIWI: **no lo ejecutes manualmente**.

Si el destino existe, el preparador se detiene. Para otro intento usa un nombre nuevo; no necesita borrar el trabajo anterior.

## Compilar

Ejecuta SIN sudo este script: él solicita privilegios exclusivamente para la compilación con KIWI.

```bash
bash ~/vespera-compilacion/vespera/dnf/iso/compilar-iso.sh \
  ~/vespera-compilacion/vespera-live-f45 \
  ~/vespera-compilacion/resultado-f45-01
```

Primero valida con:

```
kiwi-ng --type iso --profile KDE-Desktop-Live --kiwi-file Fedora.kiwi image info --description DIRECTORIO --print-xml
```

Después construye con `kiwi-ng system build`. Conserva el esquema de Live ISO de Fedora (`dmsquash`, EROFS, GRUB y Anaconda). No crea una segunda copia de la ISO mediante `result bundle`, para ahorrar espacio.

Resultados:

- `~/vespera-compilacion/resultado-f45-01/`: árbol de construcción y, si termina, la ISO.
- `~/vespera-compilacion/resultado-f45-01.log`: salida de la compilación.
- `~/vespera-compilacion/resultado-f45-01.xml`: descripción expandida/validada por KIWI (puede incluir cabeceras de registro).

La descarga y compresión pueden tardar. Si falla, conserva el registro y comparte:

```bash
tail -n 70 ~/vespera-compilacion/resultado-f45-01.log
```

Si falla antes de crear el registro, comparte el error que aparece en la terminal. No reintentes sobre un árbol a medio construir ni uses `--allow-existing-root` a ciegas. El anfitrión es Fedora 44 y el destino Fedora 45: la versión destino está explícita, pero todavía hay que comprobar la construcción cruzada en ese anfitrión.

## Prueba en Boxes

Cuando KIWI termine correctamente:

1. Crea una VM nueva, con disco virtual vacío; no reutilices la VM con tu instalación que ya funciona.
2. Arranca la ISO y verifica que entra al escritorio Live. Prueba el instalador gráfico.
3. Instala en el disco virtual **sin cifrado** para probar Plymouth Véspera.
4. Apaga, retira la ISO de la unidad virtual y arranca desde el disco.
5. Comprueba Plymouth, login, bloqueo, bienvenida, fondo, colores, icono del menú y `fastfetch`.
6. Crea un segundo usuario. Comprueba los valores iniciales; cambia el fondo y colores, cierra sesión y verifica que conserva tu elección.
7. Comprueba `cat /etc/os-release`, `findmnt -no SOURCE,FSTYPE /` y `dnf --version`. Debe ser la instalación normal en disco, con base Fedora 45.

El arranque, Anaconda, el contenido final del initramfs, Secure Boot y la persistencia tras instalar requieren estas pruebas reales. Una validación XML no los demuestra.

## Validaciones realizadas al preparar este paquete

- Cuatro pruebas automáticas con las definiciones f45 del ZIP recibido y recursos gráficos sintéticos: copia/conservación del origen, ausencia de datos personales y estados por usuario, errores ante destino existente o versión incorrecta, fallo previo a modificar salida si faltan recursos y selección alternativa de Plymouth.
- Validación real de la definición expandida con KIWI **11.1.31**, sin descargar el conjunto de paquetes de la ISO.
- Comprobación de sintaxis Bash del `config.sh` integrado y del script de compilación.
- Las pruebas previas de apariencia se conservan en `dnf/test_apariencia.py`; el usuario ya comprobó su funcionamiento en la VM Fedora KDE.
- No se ha compilado ni arrancado una ISO en este entorno.

Para repetir las pruebas del preparador:

```bash
FEDORA_KIWI_TEST="$HOME/vespera-compilacion/fedora-kiwi" \
  python3 ~/vespera-compilacion/vespera/dnf/iso/test_iso.py
```

Referencias de implementación:

- Fedora KIWI, rama f45: https://forge.fedoraproject.org/releng/kiwi-descriptions
- Archivo recibido: commit `daf359394913068f4fc18a8b7aafc404caeb8257`.
- Semántica de `root/` y `config.sh`: https://osinside.github.io/kiwi/image_description.html
- Validación mediante `image info --print-xml`: https://osinside.github.io/kiwi/commands/image_info.html
- Selección de Plymouth: https://osinside.github.io/kiwi/image_description/elements.html

El paquete no redistribuye las definiciones de Fedora ni los recursos gráficos; los toma de tus clones locales. Sus licencias originales se conservan.
