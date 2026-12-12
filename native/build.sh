#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Optional local extraction avoids modifying installed PipeWire/runtime packages.
if [ "${1:-}" = --local-deps ]; then
    mkdir -p build/deps
    (cd build/deps
     apt download libpipewire-0.3-dev libspa-0.2-dev libmysofa-dev
     for package in ./*.deb; do dpkg-deb -x "$package" root; done)
    SIXTEEND_DEV_ROOT="$PWD/build/deps/root"
fi
mkdir -p build
if [ -n "${SIXTEEND_DEV_ROOT:-}" ]; then
    cc -std=gnu11 -O3 -Wall -Wextra -Werror -I"$SIXTEEND_DEV_ROOT/usr/include/pipewire-0.3" \
       -I"$SIXTEEND_DEV_ROOT/usr/include/spa-0.2" -I"$SIXTEEND_DEV_ROOT/usr/include" \
       processor.c chain.c room.c -o build/16d-processor -l:libpipewire-0.3.so.0 -l:libmysofa.so.1 -lm
else
    cc -std=gnu11 -O3 -Wall -Wextra -Werror $(pkg-config --cflags libpipewire-0.3 libmysofa) \
       processor.c chain.c room.c -o build/16d-processor $(pkg-config --libs libpipewire-0.3 libmysofa) -lm
fi
