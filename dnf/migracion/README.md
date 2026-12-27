# Véspera Migración — integración 0.3 e interfaz 0.3

Esta carpeta reúne el inventario Linux 0.2, el inventario Windows 0.1, el
planificador de aplicaciones 0.1 y la copia local 0.1. Añade un lanzador común
y pruebas de integración. No contiene inventarios ni documentos personales.

Python 3.10 o posterior en Linux; biblioteca estándar, sin instalación ni sudo.
El colector de Windows se ejecuta por separado en PowerShell 5.1 o posterior.
La interfaz gráfica opcional requiere PySide6 (`sudo dnf install python3-pyside6`
en Fedora). Ábrela con `python3 dnf/migracion/vespera-migrar-gui.py` desde la raíz
del repositorio, sin sudo. Permite consultar propuestas, guardar/recuperar
prioridades, hacer copias locales revisadas e importar la región de USB Helper
en una botella elegida explícitamente. Consulta docs/interfaz-grafica.md
y docs/usbhelper-region.md.
El uso integrado desde el instalador todavía está pendiente.

## Desde la raíz del repositorio

```bash
python3 dnf/migracion/vespera-migrar.py --help
python3 dnf/migracion/vespera-migrar.py inventario --demo
python3 -m unittest discover -s dnf/migracion -p 'test_*.py' -v
```

| Comando | Entrada | Resultado |
|---|---|---|
| inventario | Raíz local de Linux o --demo | Inventario parcial; --json lo imprime en formato JSON |
| plan-aplicaciones | JSON del colector Windows 0.1 o --demo | Propuestas iniciales y relaciones entre carpetas |
| plan-copia | Una carpeta local y un destino nuevo | Plan con archivos, tamaños y huellas de contenido |
| copiar | El plan de copia local revisado | Copia verificada en un destino nuevo; conserva origen |

El plan de aplicaciones y el plan de copia son formatos diferentes. Esta entrega
los reúne bajo una misma entrada, pero no convierte automáticamente un inventario
Windows en rutas locales de Fedora ni ejecuta el plan de aplicaciones.

## Archivos privados fuera del repositorio

Crea un directorio de resultados aparte:

```bash
mkdir -p "$HOME/vespera-migracion-resultados"
```

Ejemplo de planificación de aplicaciones con un inventario ya obtenido:

```bash
python3 dnf/migracion/vespera-migrar.py plan-aplicaciones \
  --inventario "$HOME/Downloads/vespera-inventario-windows-20261221-141053-c27a79b2.json" \
  --priorizar USBHelperLauncher \
  --salida "$HOME/vespera-migracion-resultados/plan-aplicaciones-01"
```

Adapta la ruta de Descargas si corresponde. La carpeta de salida debe ser nueva.
Hay ocho productos en el catálogo 0.2; todo lo desconocido se
conserva como pendiente de investigación, no como incompatible.

## Copia local de la carpeta de prueba

Si ya hiciste la primera prueba, utiliza nombres nuevos:

```bash
python3 dnf/migracion/vespera-migrar.py plan-copia \
  --origen "$HOME/vespera-prueba-real/origen" \
  --destino "$HOME/vespera-prueba-real/destino-02" \
  --guardar "$HOME/vespera-prueba-real/plan-02.json"
```

Después de revisar el plan:

```bash
python3 dnf/migracion/vespera-migrar.py copiar \
  --plan "$HOME/vespera-prueba-real/plan-02.json"
```

Los datos se guardan en destino-02/archivos. No repitas estas pruebas si la copia
local ya fue validada y no hubo cambios: las pruebas de integración usan ejemplos
temporales y no necesitan tus documentos.

## Inventario Windows

Conservamos el script ya probado, sin modificar su contenido. Desde la carpeta
windows en PowerShell, indica explícitamente una carpeta de salida existente
fuera del repositorio; evita el problema observado con su salida predeterminada:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Inventario-Vespera.ps1" -SalidaDirectorio "$env:USERPROFILE\Downloads"
```

No necesitas repetir el inventario existente para probar esta integración.
Las consultas son de metadatos; no ejecuta programas descubiertos ni lee tus
documentos. Sus limitaciones se describen en windows/LEEME.md.

## Límites actuales

- No instala aplicaciones ni dependencias, crea botellas ni transfiere sesiones o contraseñas.
- La importación experimental de USB Helper solo modifica Region en una configuración
  existente y crea un respaldo; no garantiza la compatibilidad completa de la aplicación.
- No hay IA conectada ni búsqueda automática de recetas todavía.
- No comprueba disponibilidad local de OneDrive ni descarga archivos de nube.
- La copia admite una carpeta local por operación, conserva contenido y mtime
  de archivos, pero no ACL, xattrs, propietarios, enlaces o permisos originales.
- Los cambios detectados en origen, enlaces, archivos especiales, falta de
  espacio o destinos existentes bloquean la copia. No hay reanudación todavía.
- La prueba local no demuestra aún una migración completa de Windows a Linux.

Consulta docs/ para el detalle de cada módulo. Esos documentos conservan algunos
ejemplos de los prototipos; sus archivos Python ahora se encuentran en esta carpeta.

## Guardar el código

Añade únicamente dnf/migracion al commit. Su .gitignore excluye cachés y algunos
nombres habituales de resultados, pero no es un detector de datos personales:
mantén los inventarios y las muestras fuera del repositorio y revisa lo preparado.

Esta integración no requiere cambiar la receta, instalar la herramienta en la
ISO ni volver a compilarla. El catálogo de aplicaciones permanece en catalogo.json.
