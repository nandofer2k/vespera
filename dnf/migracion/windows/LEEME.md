# Véspera Migración — inventario Windows v0.1

Primer colector nativo para Windows, escrito para Windows PowerShell 5.1.
Se ejecuta con tu usuario normal. No necesita instalar Python ni Véspera.

## Ejecutarlo

1. Extrae todo el ZIP en una carpeta de tu usuario.
2. Abre esa carpeta, donde está `Inventario-Vespera.ps1`.
3. En la barra de direcciones del Explorador escribe `powershell` y pulsa Enter.
4. Ejecuta:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Inventario-Vespera.ps1"
```

`-ExecutionPolicy Bypass` se limita al nuevo proceso; no cambia permanentemente
la política de ejecución del equipo. El script no solicita elevación. Una
política administrada puede impedir su ejecución; en ese caso conserva el error.

Espera a que aparezca `Informe guardado:`. El JSON queda junto al script, con
nombre `vespera-inventario-windows-FECHA-HORA-ID.json`. Cada ejecución crea un
nombre nuevo y utiliza CreateNew: no sobrescribe informes existentes.
No ejecuta instrucciones de desinstalación ni aplicaciones que detecte.

Para una simulación con datos ficticios y comprobaciones de las transformaciones:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\Inventario-Vespera.ps1" -Demo
```

La simulación guarda un archivo `vespera-demo-windows-...json` y no consulta el
Registro ni Appx ni CIM. No es necesario ejecutarla antes del inventario real.

## Qué incluye

- Identificación de Windows (nombre, versión, compilación, arquitectura) mediante
  Win32_OperatingSystem, sin número de serie ni identificadores del dispositivo.
- Nombre y ruta del perfil de la sesión actual; no examina otros perfiles.
- Rutas de Documentos, Imágenes, Escritorio, Descargas, Música y Vídeos que estén
  declaradas en User Shell Folders. Expande variables de entorno como texto.
- Rutas OneDrive declaradas en las variables OneDrive, OneDriveConsumer y
  OneDriveCommercial. Pueden faltar otras cuentas o bibliotecas.
- Entradas Uninstall de LocalMachine y CurrentUser, vistas 32/64 disponibles:
  nombre, versión, editor, ubicación declarada y metadatos de clasificación.
- Paquetes Appx del usuario actual usando la consulta predeterminada
  Get-AppxPackage (tipos Main y Framework), con identidad, versión y arquitectura.

Las claves del Registro se abren para lectura. El colector no consulta
Win32_Product: esa consulta puede disparar comprobaciones y reparaciones MSI.

## Cómo interpretar el resultado

El JSON contiene una lista con un informe, con secciones sistema, usuarios,
aplicaciones, resumen_aplicaciones, avisos y limites. Su versión es
`0.1-windows`; el lector Linux v0.2 aún no importa informes Windows.

Las entradas del Registro se clasifican como `candidata` o
`componente_o_actualizacion` según marcas declaradas. Los paquetes Appx se
separan en `paquete_appx_por_revisar` y `dependencia_appx`. Son agrupaciones
orientativas, no una lista definitiva de lo que se podrá migrar.

Las vistas del Registro pueden repetir entradas y las entradas pueden quedar
después de desinstalar un programa. No se fusionan por nombre: dos programas
distintos pueden llamarse igual. No se afirma un número de programas únicos.
Una vista Registry32/Registry64 no demuestra la arquitectura de la aplicación.

Los nombres técnicos Appx no siempre coinciden con los del menú Inicio. No se
leen manifiestos de aplicaciones para resolverlos en esta versión.

## Límites y privacidad

El script no abre documentos, fotografías, contraseñas, cookies, tokens,
licencias ni archivos de programas. No copia datos, cambia particiones,
modifica el Registro, instala software, desactiva protecciones ni configura
Bottles. El único archivo que escribe es su nuevo informe JSON.

Las rutas se registran sin consultar su existencia ni recorrerlas. No se
descarga contenido OneDrive y no se accede a recursos UNC/red declarados en esas
rutas. No se verifican tamaños, permisos, cifrado o disponibilidad local de datos.
El informe puede mencionar una carpeta inexistente o inaccesible.

No busca aplicaciones portables, todos los juegos ni bibliotecas de otros
discos. No detecta todas las cuentas de nube, correos ni configuraciones.
Una advertencia significa consulta incompleta; no demuestra ausencia de datos.

No envía el informe a Internet. Revisa el JSON antes de compartirlo: incluye
nombres de usuario, rutas, programas y editores. Si extraes el ZIP en una carpeta
sincronizada, el servicio de esa carpeta podría sincronizar el informe como
cualquier otro archivo guardado allí.

## Validación realizada

- Análisis de sintaxis y ejecución de la demo con PowerShell 7.4.6 en Linux.
- Comprobaciones de clasificación, ausencia de nombres vacíos, exclusión de un
  campo de desinstalación ficticio, estructura JSON, acentos y controles de terminal.
- Archivo PS1 guardado en UTF-8 con BOM para Windows PowerShell 5.1.

Esto no sustituye una ejecución en Windows PowerShell 5.1. Las consultas de
Registro, CIM y Appx reales están pendientes de validación en el equipo del
usuario. Ningún resultado ficticio prueba compatibilidad de programas con Linux.

## Referencias de implementación

- https://learn.microsoft.com/en-us/powershell/scripting/samples/working-with-software-installations
- https://learn.microsoft.com/en-us/powershell/module/appx/get-appxpackage
- https://learn.microsoft.com/en-us/troubleshoot/windows-client/shell-experience/change-personal-folder-location-fails
- https://learn.microsoft.com/en-us/dotnet/api/microsoft.win32.registrykey.openbasekey
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_character_encoding?view=powershell-5.1
