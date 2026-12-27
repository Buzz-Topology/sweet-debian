#!/bin/sh
# Builds rotate. Needs wayland-scanner, libwayland-dev and libsystemd-dev (here: from gamescope-build/env.sh)
cd "$(dirname "$0")" && wayland-scanner client-header wlr-output-management-unstable-v1.xml output-management.h &&
wayland-scanner private-code wlr-output-management-unstable-v1.xml output-management.c &&
gcc -O2 -Wall -Wextra -Wno-unused-parameter -s -o rotate rotate.c output-management.c $(pkg-config --cflags --libs wayland-client libsystemd)
