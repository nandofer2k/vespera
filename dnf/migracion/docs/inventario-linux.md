# Véspera Migración 0.2 — inventario exploratorio

Primer componente de la herramienta de migración. Ejecutable en Linux con
Python 3.10 o posterior, sin dependencias externas. Todavía no es un migrador,
un exportador nativo para Windows ni una herramienta de copia de seguridad.

## Cambios de la versión 0.2

Validación previa: la v0.1 se ejecutó en una VM instalada de Véspera/Fedora 45.
Su informe tenía 1 perfil, 6 carpetas y 268 lanzadores. Entre éstos había 84
archivos kcm_ y 15 lanzadores con nombre Okular. Esto no equivale a 268 programas.
El informe de esa VM no se incluye en este paquete.

- Reconoce el alias conocido de /etc/os-release a ../usr/lib/os-release (y la
  variante absoluta) abriendo siempre usr/lib/os-release dentro de la raíz
  seleccionada. No sigue cadenas de enlaces ni destinos arbitrarios. Registra
  archivo_identificacion. Un archivo regular en /etc conserva precedencia.
- Añade metadatos NoDisplay, Categories, OnlyShowIn, NotShowIn y presencia de
  TryExec; no exporta ni ejecuta Exec o TryExec.
- Clasifica las entradas en candidatas, ajustes, sin menú, condicionales y por
  revisar. El prefijo kcm_ es una heurística explícita; Settings se basa en la
  categoría declarada. NoDisplay=true sólo significa que el lanzador no debe
  mostrarse en menús, no que sea inútil o que su aplicación no pueda migrarse.
- Conserva en el JSON las entradas clasificadas, incluso las sin menú. No
  fusiona por nombre: dos programas distintos podrían llamarse igual.
- El texto muestra primero los candidatos y un resumen por grupos.

La v0.1 no guardaba estos metadatos; hay que consultar de nuevo la VM con v0.2.
No podemos calcular la clasificación completa sólo a partir del JSON anterior.
Hidden=true sigue omitiéndose como en v0.1. No se resuelven prioridades entre
lanzadores globales y de usuario; no es una reproducción exacta de su menú.
No se comprueban ejecutables, paquetes instalados ni compatibilidad. La cantidad
de programas únicos queda sin determinar (null en el JSON).

## Primera prueba: datos ficticios

Extrae este paquete en una carpeta nueva de tu laptop Fedora o VM Véspera.
No necesita instalar paquetes ni recompilar la ISO. Ejecuta sin sudo:

```bash
python3 dnf/migracion/inventario.py --demo
```

La demo crea árboles artificiales en una carpeta temporal y los elimina al
terminar. Debe mostrar «Fedora Linux (simulación)» con el perfil demo, Documentos,
Imágenes y Krita, seguido de Windows con otro perfil demo, Documents, Pictures,
OneDrive y un programa ficticio. No ejecuta aplicaciones ni usa tus documentos.

## Segunda prueba: la VM de Véspera

Después de validar la demo, dentro de la VM y sin sudo:

```bash
python3 dnf/migracion/inventario.py --origen /
```

Esto consulta metadatos del sistema y carpetas de perfiles, sin transferir datos.
Puede mostrar avisos de permiso o de enlaces omitidos; no añadas sudo sólo para
eliminarlos. Las rutas no accesibles no significan que no tengan datos.

Para un informe estructurado, `--json` imprime una lista de informes por stdout:

```bash
python3 dnf/migracion/inventario.py --origen / --json
```

El informe incluye nombres de usuarios, rutas de carpetas y nombres de
aplicaciones; revísalo antes de compartirlo. No hay conexión de red ni IA remota.
La invocación normal no escribe informes automáticamente.

## Alcance real

- Linux: consulta /etc/os-release, con /usr/lib/os-release como alternativa;
  detecta directorios bajo /home y los relaciona con /etc/passwd cuando puede.
- Carpetas: detecta nombres habituales en español/inglés y algunas rutas de
  user-dirs.dirs bajo el mismo hogar. Una carpeta encontrada puede estar vacía;
  no se cuenta, abre ni calcula el tamaño de sus documentos o fotos.
- Aplicaciones Linux: lee nombres y tipo de lanzadores .desktop de los
  directorios habituales globales y de usuario. No ejecuta su campo Exec.
- Árbol Windows examinado desde Linux: reconoce Windows/System32/config y Users.
  No determina la versión exacta ni lee el Registro. Los directorios de
  Program Files son candidatos, no prueba de instalación ni de compatibilidad.
- OneDrive: señala el directorio, sin asegurar que sus datos estén descargados.
- Los avisos, límites y evidencias están incluidos en el JSON.

Perfiles fuera de /home o Users, Flatpak, apps por usuario de Windows, carpetas
redirigidas, bibliotecas de juegos y unidades adicionales aún pueden faltar.
Los nombres Windows se esperan con su escritura habitual. No calcula espacio
requerido, no inventaría cuentas en línea y no selecciona versiones de Linux.

Salvo el alias conocido de os-release, no sigue symlinks en el árbol examinado;
omite archivos especiales y limita
las lecturas de metadatos y las entradas listadas por directorio. La raíz que
se proporciona se resuelve explícitamente. No es una barrera de aislamiento
frente a sistemas hostiles, montajes o cambios concurrentes.

No monta ni desbloquea discos, no cambia particiones, no instala paquetes y
no copia archivos personales. La lectura puede actualizar atime si el montaje
lo permite: no equivale a montar el disco en modo de sólo lectura. Para discos
reales hay que preparar por separado el acceso autorizado al sistema de archivos.

## Windows 11 de las laptops importantes

No arranques otra ISO ni conectes sus discos para probar esta versión. La próxima
fase será un colector que se ejecute desde el propio Windows y exporte el
inventario, sin instalar Véspera. Ese colector aún no está incluido. Los árboles
ficticios sólo prueban la lógica; no validan compatibilidad con un Windows real.

## Próximas fases

1. Validar la nueva clasificación en la misma VM de Véspera.
2. Añadir exportación nativa desde Windows y detección de programas por Registro.
3. Mostrar un plan seleccionable con tamaños, conflictos y destinos.
4. Copiar datos de prueba, verificar el resultado y registrar cada operación;
   conservar siempre el origen durante esas pruebas.
5. Añadir un catálogo comprobado de aplicaciones Linux y recetas de Bottles.
   Muchos programas Windows necesitan reinstalación: copiar Program Files no basta.
6. Integrar la interfaz con el instalador. La IA podrá explicar o sugerir
   equivalencias; la copia y sus verificaciones serán funciones deterministas.

## Desarrollo y validación

```bash
python3 dnf/migracion/test_inventario.py
```

Pasaron 20 pruebas sobre árboles sintéticos: detección de Linux/Windows, rutas XDG,
conservación de contenidos/modos del origen, ausencia de lecturas personales,
symlinks, FIFO, límites, permisos, rutas inválidas y caracteres de terminal.
También se probó la clasificación, la conservación de entradas con igual nombre
y los alias de os-release, incluido el rechazo de destinos externos y cadenas
de enlaces. Se ejecutó la demo completa. La v0.1 ya se probó en la VM del usuario;
la v0.2 está pendiente de esa prueba. No hay validación con un Windows real.
Los tests generan únicamente archivos ficticios temporales.

Este ZIP sólo contiene dnf/migracion; no reemplaza el instalador de apariencia,
los scripts de ISO ni el arranque. Puede integrarse posteriormente en una rama
propia del repositorio, después de las primeras pruebas.

## Referencias

- https://www.freedesktop.org/software/systemd/man/262/os-release.html
- https://specifications.freedesktop.org/desktop-entry/latest/recognized-keys.html
- https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid
