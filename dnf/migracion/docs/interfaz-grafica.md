# Véspera Migración — interfaz gráfica 0.2

Actualiza la interfaz 0.1 (commit ee4f9c8). Añade prioridades persistentes y amplía
el catálogo de tres a ocho productos. Actualiza el planificador y su resumen;
conserva el formato de plan 0.1-plan y el motor de copia. No cambia la ISO.

## Abrir en Fedora / Véspera

Instala una vez la dependencia mediante DNF, si aún no está instalada:

```bash
sudo dnf install python3-pyside6
```

Cierra la ventana anterior. Conserva una copia de dnf/migracion fuera del
repositorio antes de extraer esta actualización con `unzip -o` en su raíz.
El ZIP contiene únicamente los archivos nuevos o actualizados de migración.
Abre con tu usuario normal, sin sudo:

```bash
python3 dnf/migracion/vespera-migrar-gui.py --demo
```

Sin --demo abre la misma ventana vacía. El ejemplo solo carga propuestas
ficticias en memoria; no examina tu sistema ni copia archivos.
La apariencia usa el tema de Qt de tu sesión. No es necesario reconstruir la ISO.

## Aplicaciones

1. Usa **Ver ejemplo** o **Abrir inventario…**. El formato admitido es el JSON
   del colector Windows 0.1, tanto objeto como lista de un único informe.
   Todavía no admite el inventario Linux ni un plan de aplicaciones ya guardado.
2. Busca por nombre/editor o filtra candidatas, propuestas Linux y pendientes.
   Selecciona una fila para ver la versión registrada, la referencia y las tareas
   pendientes. Seleccionar una fila solo muestra sus detalles.
3. Marca la casilla **Prioridad** de las aplicaciones que más te interesan.
   Puedes usar **Solo prioritarias** para verlas juntas. Marcar no instala ni
   selecciona nada para ejecutar: solo indica qué investigar primero.
4. **Guardar propuestas…** crea una subcarpeta nueva con plan.json y resumen.txt
   dentro de la carpeta que elijas. Incluye las prioridades y su resumen.
   Guarda los resultados fuera del repositorio.
5. Para volver a ellas otro día, abre el mismo inventario y pulsa **Recuperar
   prioridades…**, seleccionando el plan.json anterior. Solo recupera marcas
   cuyo registro original completo coincida. Conserva las marcas actuales y
   cuenta las que no coincidan; nunca reemplaza propuestas con datos del archivo
   importado. Si cambió una versión, editor, ruta u otro dato original, revisa
   y marca ese registro de nuevo. El lector admite archivos de hasta 8 MiB.

Los cambios de prioridad sin guardar aparecen señalados. Al cerrar o abrir
otro inventario, puedes volver para guardarlos o descartarlos expresamente.
Un fallo al guardar conserva el aviso. Recuperar prioridades no abre rutas,
ejecuta órdenes ni modifica el inventario original.

El catálogo incluye Blender, OBS Studio, Telegram Desktop, VLC, Git, CMake,
Sunshine y Steam. Una propuesta de versión Linux no confirma funcionamiento ni
importación de ajustes. USBHelperLauncher y los demás productos sin coincidencia
siguen pendientes de investigación. Las referencias se muestran como texto;
la ventana no navega ni ejecuta órdenes obtenidas del inventario.
Cada ficha reconocida muestra su referencia y fecha de revisión. Steam se
refiere solo al cliente; sus juegos y SteamVR requieren evaluación aparte.
Consulta docs/catalogo-linux.md para el alcance de las nuevas propuestas.

Las carpetas de Windows se cuentan en el resumen, pero no se montan, convierten
en rutas Linux ni se seleccionan para copiar automáticamente. Los solapamientos
siguen siendo comparaciones de rutas declaradas, sin inspeccionar sus archivos.

## Copia local

1. Para la primera prueba, elige una carpeta pequeña de muestras; por ejemplo,
   la carpeta origen que ya probaste con el CLI.
2. Elige una carpeta existente donde guardar el resultado e indica un nombre
   nuevo, por ejemplo destino-gui-01. El destino final será
   destino-gui-01/archivos. No se combina con copias anteriores.
3. Pulsa **Analizar carpeta**. Lee los archivos para calcular tamaños y huellas
   de contenido. Muestra la lista completa de archivos, el número de subcarpetas,
   los bytes y el espacio libre. Esta operación no copia nada.
4. **Guardar plan…** es opcional; el plan en memoria basta para copiar. El JSON
   guardado sirve con el CLI existente. Debe guardarse fuera del origen y destino
   y con un nombre nuevo; no se sobrescriben planes.
5. Pulsa **Revisar y copiar…**. Comprueba las rutas del cuadro de confirmación y
   pulsa **Copiar y verificar**. Volver o Escape no inicia la copia.
6. Espera el resultado. La operación vuelve a comprobar el origen y el espacio,
   copia y verifica el contenido. Un éxito muestra COPIA VERIFICADA y la ruta de
   resultado.json. Abre las muestras copiadas para completar la prueba manual.

Cambiar cualquier ruta invalida el plan y exige analizar de nuevo. Una copia
consume el plan: no se puede pulsar otra vez para reutilizar el mismo destino.
El trabajo ocurre en otro hilo; la ventana sigue respondiendo. Durante una
operación se bloquean los controles que cambian datos y el cierre normal de la
ventana. No hay cancelación ni reanudación en esta versión. El indicador de
actividad no representa un porcentaje ni estima el tiempo restante.

Ante un error se conservan los originales. Si se creó el destino, puede quedar
una copia parcial y un resultado.json marcado incompleto. No se borran esos
archivos automáticamente. Tras resolver la causa, usa otro destino y vuelve a
analizar. Si el fallo sucede antes de crear el destino, no habrá informe en él.

## Alcance y pruebas

La copia conserva las mismas restricciones de docs/copia-local.md: una carpeta
local, máximo 10 000 archivos y carpetas, 64 niveles, archivos regulares, sin
enlaces ni cruces de sistema de archivos. Conserva contenido y mtime de archivos;
no ACL, xattrs, propietarios, permisos originales ni fechas de directorios.
No determina disponibilidad de OneDrive ni descarga contenido de la nube.
No equivale a una copia completa del sistema ni transfiere aplicaciones.

No hay instalaciones automáticas, recetas Bottles, IA ni transferencia de
credenciales. Los archivos personales y sus informes deben quedarse fuera de Git.

Pruebas de la interfaz con archivos ficticios:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover \
  -s dnf/migracion -p 'test_gui.py' -v
```

Son 21 pruebas Qt: carga, filtros, JSON inválido, análisis sin copia, confirmación,
cancelación, copia verificada, cambio de rutas/origen, falta de espacio, enlaces,
destino existente, exportación y respuesta de la ventana durante el trabajo.
También cubren prioridades, exportación/recuperación y avisos de cambios.
Hay siete pruebas del recuperador y dos nuevas del catálogo. Con PySide6,
la suite integrada suma 84 pruebas:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover \
  -s dnf/migracion -p 'test_*.py' -q
```

Sin PySide6 se omiten las 21 pruebas Qt; el CLI sigue funcionando con la
biblioteca estándar. Esta entrega se probó con Qt 6.12.1 en modo offscreen y
se inspeccionó visualmente. Queda probar su integración con el escritorio KDE
de Véspera y sus diálogos nativos en la máquina del usuario.

## Desarrollo posterior

Después de probar esta ventana: recetas de instalación y compatibilidad
validadas, además de un flujo específico para relacionar las
carpetas del inventario con datos realmente accesibles desde Linux. La interfaz
actual mantiene separados el informe de aplicaciones y la copia local.

## Preferencias de USB Helper (interfaz 0.3)

La tercera pestaña permite elegir un JSON exportado, una botella y su user.config.
Muestra el cambio de Region antes de pedir el cierre de USB Helper y la confirmación.
Solo escribe si hay cambios y crea un respaldo exacto. Consulta [usbhelper-region.md](usbhelper-region.md).
