# Véspera Planificador — catálogo 0.2

Primera etapa de planificación para inventarios de Windows generados por
Inventario-Vespera.ps1 versión 0.1-windows. Requiere Python 3.10 o posterior,
sin dependencias adicionales. Pruebas ejecutadas en Linux; no probado en Windows.

Lee exclusivamente el JSON indicado y catalogo.json. Escribe un plan nuevo y un
resumen en su carpeta de resultados. No instala, copia ni ejecuta aplicaciones;
no consulta Internet ni explora rutas del inventario. No necesita sudo.

## Prueba con datos ficticios en Fedora

Extrae el ZIP y entra en su carpeta. Ejecuta:

```bash
python3 -m unittest -v test_planificador.py
python3 planificador.py --demo --priorizar USBHelperLauncher
```

La simulación contiene tres entradas que se consolidan en dos registros,
una propuesta Linux y una relación entre carpetas. No representa tu equipo.

## Tu inventario de Windows

Copia a Fedora el JSON generado en Windows. No hace falta volver a ejecutarlo.
Desde la carpeta del planificador:

```bash
python3 planificador.py \
  --inventario "$HOME/Downloads/vespera-inventario-windows-20261221-141053-c27a79b2.json" \
  --priorizar USBHelperLauncher
```

Si Descargas está traducida o el archivo está en otro sitio, sustituye la ruta.
Puedes repetir --priorizar con otros nombres exactos del inventario; conserva
las comillas si el nombre tiene espacios. Las prioridades no encontradas se avisan.

Cada ejecución crea una carpeta vespera-plan-FECHA-HORA-ID en el directorio
actual, con plan.json y resumen.txt. También puedes usar --salida con una carpeta
que todavía no exista. Nunca se sobrescribe una carpeta de resultados existente.

## Qué hay implementado

- Conserva todas las entradas y su clasificación original, incluso componentes
  y aplicaciones desconocidas. No interpreta esa clasificación como descarte.
- Consolida entradas de registro idénticas salvo vista 32/64 bits. Exige ámbito
  y clave de procedencia; conserva los índices originales y las vistas.
- Propone versión Linux para Blender, OBS Studio, Telegram Desktop, VLC, Git,
  CMake, Sunshine y Steam cuando coinciden exactamente nombre y editor.
  Las fuentes y sus fechas están en catalogo.json. No confirma compatibilidad
  de versiones, juegos ni configuraciones. Consulta catalogo-linux.md.
- Mantiene los demás productos pendientes de investigación. No significa que
  sean incompatibles. USBHelperLauncher se puede marcar prioritario pero no
  tiene una receta Bottles probada.
- Detecta relaciones textuales padre/hija y rutas iguales de Windows,
  respetando componentes y comparando sin distinguir mayúsculas. No resuelve
  enlaces, uniones ni accesos directos. Rutas relativas o con .. quedan sin analizar.

## Límites y siguiente paso

Esto es un planificador preliminar, no un migrador completo. No localiza los
ajustes de las aplicaciones ni verifica tamaños, disponibilidad de OneDrive,
compatibilidad de versiones, periféricos o credenciales. No descarga datos de
la nube. El catálogo puede ampliarse independientemente de la ISO.

El plan conserva nombres de programas y rutas personales: es un archivo privado.
Para comentar el resultado basta con el resumen de terminal. No es necesario
publicar el plan completo en GitHub.

La copia local ya está disponible por separado (transferir.py y la interfaz Qt).
Los solapamientos se señalan para resolverlos antes de copiar, pero el plan de
aplicaciones todavía no se convierte en un plan de copia ni resuelve las rutas
de Windows. La interfaz permite marcar y recuperar prioridades; el CLI conserva
su opción --priorizar. Las prioridades no autorizan instalaciones.

## Validación de esta entrega

Se incluyen pruebas automáticas de deduplicación conservadora, nombres iguales
de fabricantes diferentes, solapamientos, datos inválidos, prioridades, formato
de Windows con BOM y rechazo de sobrescritura. El inventario real de prueba
no se incluye en el ZIP.
