# USB Helper: región en una botella existente

Integración experimental basada en el importador 0.4. No instala USB Helper,
dependencias ni Bottles, y no inicia ejecutables. El usuario elige el destino.

## Alcance comprobado

El 26 de diciembre de 2026, en una VM Véspera Fedora 45, Bottles con ejecutor
soda-11.0-10 y dotnet48, el usuario comprobó en una copia de botella:

- Cambio de Region a EUR y arranque posterior hasta la pantalla del enlace.
- Importación de Region=USA desde su JSON de Windows, cierre y reapertura correctos.
- El acceso directo de la copia debe apuntar a un ejecutable dentro de la copia;
  se observó un acceso heredado que apuntaba a la botella original.

Esto valida esa preferencia y ese tramo del arranque en esa instalación. No se
ha probado el uso completo de la aplicación ni una migración completa de Windows.
La nueva interfaz Qt tiene pruebas automatizadas con archivos ficticios; su prueba
manual en la VM queda pendiente. Los filtros KOR/JPN/EUR/USA siguen sin migrarse.

## Usar la interfaz

1. Cierra USB Helper en la botella elegida. Trabaja primero con una copia conocida.
2. Abre `python3 dnf/migracion/vespera-migrar-gui.py`, sin sudo.
3. En **3 · Preferencias de USB Helper**, abre el JSON de preferencias exportado
   de Windows. No es el inventario de aplicaciones ni un plan guardado.
4. Elige la carpeta de la botella, la que contiene `drive_c`. Por defecto el selector
   abre `~/.var/app/com.usebottles.bottles/data/bottles/bottles`.
5. Selecciona explícitamente el user.config. No se elige automáticamente aunque
   solo haya uno. Los alias simbólicos y respaldos no se ofrecen como candidatos.
6. Pulsa **Ver cambio propuesto**. Revisa botella, ruta y Region actual/nueva.
7. Confirma que cerraste USB Helper, pulsa **Revisar y aplicar con respaldo…**
   y acepta el cambio en el diálogo. El botón por defecto vuelve sin aplicar.
8. Conserva la ruta del respaldo mostrado. Abre el acceso de esa misma botella,
   cierra y vuelve a abrir para comprobarla.

Si la región ya coincide, aplicar permanece deshabilitado: no se reescribe el
archivo ni se crea un respaldo. Esa comprobación no demuestra una importación
con cambios. No cambies otras preferencias para forzar la prueba.

Si faltan las preferencias iniciales, se bloquea: configura una región mediante
la propia aplicación y vuelve a revisar. No se crean secciones ni claves ausentes.

## Terminal

```bash
python3 dnf/migracion/vespera-migrar.py region-usbhelper \
  --preferencias /ruta/al/exportado.json \
  --config /ruta/explicita/a/user.config
```

Sin `--aplicar` solo compara. Añade esa opción después de cerrar USB Helper y
revisar el destino. La CLI exige `--config`; no selecciona la botella original
por defecto. El flujo GUI además conserva la instantánea de la vista previa y
rechaza cambios posteriores en el JSON o el archivo de destino.

## Respaldo y límites

- Antes de reemplazar el archivo, guarda sus bytes originales en un archivo nuevo
  `user.config.vespera-respaldo-<identificador>.bak`, junto al destino, con modo 0600.
- El respaldo contiene toda la configuración. Es privado: no lo incluyas en Git
  ni lo publiques. La interfaz solo muestra Region y las rutas necesarias.
- Reemplaza mediante un archivo temporal en la misma carpeta y comprueba los
  bytes escritos. Ante un error muestra la ruta del respaldo si llegó a crearlo.
- XML se vuelve a serializar en UTF-8: puede cambiar su formato textual. Se
  conservan semánticamente los demás ajustes; no se importan identificadores,
  rutas, enlaces, sesiones ni credenciales del equipo Windows.
- Rechaza enlaces simbólicos, JSON duplicado o fuera del esquema, XML con DTD o
  entidades, tamaños excesivos, secciones ambiguas y Region ausente/desconocida.
- La casilla de cierre es una declaración del usuario, no un detector de procesos.
  No ejecutes la aplicación ni edites sus archivos mientras se aplica. No es una
  garantía frente a otros procesos que modifiquen rutas concurrentemente.
- No restaura automáticamente al detectar un fallo de arranque. Cierra USB Helper,
  conserva una copia del estado fallido y restaura el respaldo exacto indicado en
  esa operación, no uno elegido por fecha entre respaldos de otra botella.

## Validación

```bash
python3 -m unittest discover -s dnf/migracion -p 'test_*.py' -q
```

Las pruebas usan archivos ficticios. Incluyen cancelación, selección explícita,
vista previa sin escrituras, respaldo exacto, región idéntica, cambios concurrentes
detectables, conservación de otros ajustes, fallos de reemplazo y controles Qt.
