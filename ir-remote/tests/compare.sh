#!/bin/bash
# compare.sh FIRMWARE: FIRMWARE is a copy of github.com/flipperdevices/flipperzero-firmware
set -e
here=$(dirname "$(readlink -f "$0")"); src=$(readlink -f "$1")/lib/infrared/encoder_decoder; t=$(mktemp -d); mkdir -p "$t/core"
cat > "$t/core/check.h" <<'C'
#pragma once
#include <assert.h>
#include <stdlib.h>
#define furi_assert(...) ((void)0)
#define furi_check(x) assert(x)
#define furi_crash(...) abort()
C
cat > "$t/core/common_defines.h" <<'C'
#pragma once
#define COUNT_OF(x) (sizeof(x) / sizeof((x)[0]))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define UNUSED(x) (void)(x)
C
for f in core_defines furi; do echo "#include <core/common_defines.h>" > "$t/core/$f.h"; done
cat > "$t/furi.h" <<'C'
#include <core/common_defines.h>
C
gcc -O1 -w -I"$t" -I"$src" -include core/check.h -include core/common_defines.h "$here/flipper.c" "$src/infrared.c" "$src"/*/*.c -o "$t/flipper"
python3 "$here/compare.py" "$t/flipper" "$here"/../library/*.ir; r=$?
rm -r "$t"; exit $r
