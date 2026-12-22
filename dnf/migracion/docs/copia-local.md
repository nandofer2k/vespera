# Véspera — copia local 0.1

Primer prototipo para una carpeta pequeña de prueba elegida manualmente.
Linux y Python 3.10 o posterior, sin dependencias adicionales. No necesita sudo.
Esta entrega es independiente del planificador de aplicaciones y de la ISO.

## Paso 1: preparar el plan

Desde la carpeta extraída, con las copias de muestra ya preparadas:

```bash
python3 transferir.py plan \
  --origen "$HOME/vespera-prueba-real/origen" \
  --destino "$HOME/vespera-prueba-real/destino-01" \
  --guardar "$HOME/vespera-prueba-real/plan-01.json"
```

Lee localmente el contenido para calcular SHA-256 y tamaños. No lo envía a
Internet ni lo copia. El JSON contiene rutas, tamaños, metadatos y hashes,
no el contenido de los documentos. Es privado: no hace falta subirlo a GitHub.
El destino y el archivo de plan deben ser nuevos y sus padres deben existir.

## Paso 2: revisar y copiar

Comprueba que el origen, destino y cantidad de archivos mostrados sean los
esperados. No modifiques los ejemplos entre preparar el plan y copiar.

```bash
python3 transferir.py copiar \
  --plan "$HOME/vespera-prueba-real/plan-01.json"
```

Vuelve a analizar el origen y rechaza un plan que ya no coincide. Crea
destino-01/archivos para los datos y destino-01/resultado.json para el resultado.
Si termina bien muestra COPIA COMPLETADA Y VERIFICADA. Los originales permanecen.
Puedes abrir las copias con tu gestor de archivos y comprobarlas normalmente.

## Qué comprueba

- Rechaza destinos y planes existentes, incluyendo enlaces.
- Rechaza origen y destino contenidos uno dentro del otro.
- Rechaza enlaces y archivos especiales en el árbol, sin saltarlos silenciosamente.
- No sigue enlaces en los componentes de las rutas.
- Rechaza árboles que atraviesen otro dispositivo de sistema de archivos.
- Verifica el contenido de cada archivo copiado contra su SHA-256 planificado.
- Comprueba de nuevo el origen al terminar; los cambios detectados impiden declarar éxito.
- Comprueba espacio libre con margen de 16 MiB; una carrera por espacio puede causar
  un fallo posterior que queda marcado como incompleto.
- Conserva carpetas vacías y fechas de modificación de archivos.
- Sincroniza archivos y directorios antes de registrar éxito.

## Si algo falla

Los originales se conservan. Si se había creado el destino, puede contener
archivos parciales y un resultado incompleto. No se reutiliza ese destino.
Conserva el mensaje de error para revisarlo. No borres el origen ni consideres
un resultado incompleto como una migración terminada.

Si el origen cambió, prepara un nuevo plan con otros nombres, por ejemplo
plan-02.json y destino-02. No edites manualmente el plan para forzar su aceptación.

## Límites de esta prueba

No es aún un respaldo completo ni una migración Windows/Linux. Úsala con las
copias pequeñas preparadas para esta prueba. No admite automáticamente plan.json
del inventario de aplicaciones: origen y destino se eligen aquí explícitamente.

No preserva ACL, propietarios, permisos de ejecución, xattrs, enlaces, estructura
dispersa ni fechas de directorios. Crea datos privados (archivos 0600, carpetas
0700); los hardlinks se copian como archivos independientes. No restaura sesiones
ni instala aplicaciones. No resuelve OneDrive ni archivos disponibles solo en la
nube, y no cuenta con reanudación. No hay instantánea del origen: se detectan
cambios mediante hashes y metadatos, pero no se garantiza coherencia de un árbol
modificado continuamente por otros procesos. La lectura puede actualizar atime.

Límites operativos: 10000 entradas, 64 niveles, plan de hasta 16 MiB. El análisis
lee todos los bytes y puede tardar con archivos grandes. La estimación de espacio
usa tamaño lógico y no predice compresión, cuotas o reservas del sistema de archivos.
Esta versión está pensada para carpetas locales regulares, sin montajes especiales.

## Pruebas

```bash
python3 -m unittest -v test_transferir.py
```

Las pruebas usan datos temporales y cubren integridad, cambios de origen,
sobrescritura, enlaces, archivos especiales, planes manipulados, espacio
insuficiente y fallos durante la copia.
