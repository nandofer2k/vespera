#!/bin/bash
# Ejecutar sin sudo; solicita privilegios sólo al lanzar KIWI.
set -euo pipefail
if (( EUID == 0 )); then
    echo 'Ejecuta este script SIN sudo.' >&2
    exit 1
fi
if (( $# != 2 )); then
    echo 'Uso: bash compilar-iso.sh DIRECTORIO_DEFINICION DIRECTORIO_RESULTADO_NUEVO' >&2
    exit 1
fi
description=$(realpath -e -- "$1")
result=$(realpath -m -- "$2")
[[ $(uname -m) == x86_64 ]] || { echo 'Esta prueba es para x86_64.' >&2; exit 1; }
[[ -f "$description/vespera-build.json" ]] || { echo 'Falta preparar la definición.' >&2; exit 1; }
[[ ! -e "$result" && ! -L "$result" ]] || { echo 'El directorio de resultados ya existe. Usa otro nombre.' >&2; exit 1; }
case "$result/" in "$description/"*) echo 'El resultado debe estar fuera de la definición.' >&2; exit 1;; esac
mkdir -p -- "$(dirname -- "$result")"
log="${result}.log"
[[ ! -e "$log" && ! -L "$log" ]] || { echo 'Ya existe el registro. Usa otro destino.' >&2; exit 1; }
command -v kiwi-ng >/dev/null
printf 'Espacio disponible para la compilación:\n'
df -h -- "$(dirname -- "$result")"
printf '\nMemoria disponible (cierra las VM antes de continuar):\n'
free -h
# Valida y guarda el XML expandido antes de pedir privilegios o descargar paquetes.
kiwi-ng --type iso --profile KDE-Desktop-Live --kiwi-file Fedora.kiwi \
    image info --description "$description" --print-xml > "${result}.xml"
printf '\nValidación terminada. Comenzando; registro: %s\n' "$log"
set +e
sudo kiwi-ng --type iso --profile KDE-Desktop-Live --kiwi-file Fedora.kiwi \
    system build --description "$description" --target-dir "$result" 2>&1 | tee "$log"
statuses=("${PIPESTATUS[@]}")
status=${statuses[0]}
set -e
if (( status != 0 )); then
    printf '\nLa compilación falló (código %s). Conserva el registro: %s\n' "$status" "$log" >&2
    exit "$status"
fi
if (( statuses[1] != 0 )); then
    echo 'KIWI terminó, pero no se pudo guardar todo el registro. Revisa el espacio libre.' >&2
    exit 1
fi
printf '\nCompilación terminada. Archivos ISO:\n'
find "$result" -maxdepth 1 -type f -name '*.iso' -print
printf 'Falta probar el arranque y la instalación en Boxes.\n'
