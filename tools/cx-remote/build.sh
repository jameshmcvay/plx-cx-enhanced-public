#!/bin/sh
# Deliberate private helper build. Not included in public/upstream packages.
set -eu
repo=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
: "${WEBOS_SDK:?set WEBOS_SDK to the local webOS NDK}"
out=${1:?usage: build.sh OUTPUT_DIRECTORY}
mkdir -p "$out"
"$WEBOS_SDK/bin/arm-webos-linux-gnueabi-gcc" \
  --sysroot="$WEBOS_SDK/arm-webos-linux-gnueabi/sysroot" \
  -std=c11 -Wall -Wextra -Werror -Os -static "$repo/tools/cx-remote/watch.c" -o "$out/watch"
cp "$repo/tools/cx-remote/start.sh" "$out/start.sh"
chmod 755 "$out/watch" "$out/start.sh"
(cd "$out" && shasum -a 256 watch start.sh > manifest.sha256)
