#!/bin/sh
# fn.sh <dekomp.c> <adresse 8-stellig hex> : gibt die Funktion aus
awk -v a="$2" '/^\/\/ ===== /{p=($5==a)} p' "$1"
