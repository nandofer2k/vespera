# Véspera Migración — interfaz gráfica 0.1

Complemento opcional para la integración de migración 0.3 (commit be5475c).
Añade gui.py, vespera-migrar-gui.py, test_gui.py y este documento. No reemplaza
el motor de copia, el catálogo ni el CLI; tampoco cambia la receta de la ISO.

## Abrir en Fedora / Véspera

Instala una vez la dependencia mediante DNF, si aún no está instalada:

```bash
sudo dnf install python3-pyside6
```

Extrae el ZIP desde la raíz de tu repositorio con `unzip -n` para añadir los
cuatro archivos sin sobrescribir otros. Abre con tu usuario normal, sin sudo:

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
3. **Guardar propuestas…** crea una subcarpeta nueva con plan.json y resumen.txt
   dentro de la carpeta que elijas. Guarda los resultados fuera del repositorio.

El catálogo conserva sus tres productos iniciales: Blender, OBS Studio y
Telegram Desktop. Una propuesta de versión Linux no confirma funcionamiento ni
importación de ajustes. USBHelperLauncher y los demás productos sin coincidencia
siguen pendientes de investigación. Las referencias se muestran como texto;
la ventana no navega ni ejecuta órdenes obtenidas del inventario.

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

Son 14 pruebas: carga, filtros, JSON inválido, análisis sin copia, confirmación,
cancelación, copia verificada, cambio de rutas/origen, falta de espacio, enlaces,
destino existente, exportación y respuesta de la ventana durante el trabajo.
Con PySide6, la suite integrada suma 68 pruebas:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover \
  -s dnf/migracion -p 'test_*.py' -q
```

Sin PySide6 se omiten las 14 pruebas Qt; el CLI sigue funcionando con la
biblioteca estándar. Esta entrega se probó con Qt 6.12.1 en modo offscreen y
se inspeccionó visualmente. Queda probar su integración con el escritorio KDE
de Véspera y sus diálogos nativos en la máquina del usuario.

## Desarrollo posterior

Después de probar esta ventana: selección de prioridades por aplicación,
catálogo de compatibilidad revisado y un flujo específico para relacionar las
carpetas del inventario con datos realmente accesibles desde Linux. La interfaz
actual mantiene separados el informe de aplicaciones y la copia local.
