# Catálogo 0.2 — disponibilidad documentada, migración pendiente

La ampliación añade cinco productos comprobados en fuentes primarias el
22 de diciembre de 2026. Las tres entradas anteriores conservan su fecha de
revisión. No se descargaron ni ejecutaron las aplicaciones durante esta revisión.

| Producto añadido | Evidencia oficial | Trabajo pendiente en Véspera |
|---|---|---|
| VLC media player | [Repositorio de VideoLAN](https://github.com/videolan/vlc), sección Platforms: GNU/Linux | Probar formatos, dispositivos, listas y rutas; revisar ajustes antes de importar. |
| Git | [Instalación de Git en Linux](https://git-scm.com/install/linux), incluida Fedora | Revisar repositorios, finales de línea y permisos; configurar autenticación por separado. |
| CMake | [Descargas de Kitware](https://cmake.org/download/), binarios Linux | Elegir versiones y toolchain; generar un directorio de compilación nuevo para Linux. |
| Sunshine | [Documentación de LizardByte](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2getting__started.html), Linux y Fedora/OpenSUSE | Probar GPU, captura, audio y entrada; adaptar rutas y volver a emparejar clientes. |
| Steam | [Steam for Linux de Valve](https://github.com/ValveSoftware/steam-for-linux), requisitos del cliente para Ubuntu | Validar instalación en Fedora/Véspera y cada juego por separado, incluidas partidas y sistemas antitrampas. |

Se conservan Blender, OBS Studio y Telegram Desktop. Cada registro del catálogo
lleva un nombre, editores admitidos, fuente, fecha y comprobaciones pendientes.
La coincidencia exige nombre y editor completos (ignorando mayúsculas); no usa
coincidencias por prefijo ni considera un nombre como prueba de autenticidad.
SteamVR, por ejemplo, no coincide con Steam. Una entrada desconocida permanece
pendiente, no se declara incompatible ni se envía automáticamente a Bottles.

Las propuestas solo confirman disponibilidad Linux documentada para el producto,
no la migración de su versión concreta, configuración, complementos o datos.
Marcar prioridad no cambia ese estado. USBHelperLauncher continúa pendiente de
investigación; todavía no se incluye ninguna receta de Bottles probada.

El inventario Windows usado en la prueba conserva sus 575 entradas originales,
566 registros tras consolidar nueve repeticiones y siete carpetas declaradas.
Con este catálogo obtiene ocho propuestas Linux y 558 registros pendientes.
Son registros, no un recuento de programas únicos. El inventario privado no forma
parte del paquete, de los ejemplos ni de las pruebas del repositorio.
