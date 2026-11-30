#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
sdk=${WEBOS_SDK:-$HOME/webos-ndk/arm-webos-linux-gnueabi_sdk-buildroot}
sysroot=$sdk/arm-webos-linux-gnueabi/sysroot
output=${1:?usage: build-bridge.sh OUTPUT_FILE}
"$sdk/bin/arm-webos-linux-gnueabi-gcc" --sysroot="$sysroot" \
  -std=c11 -Os -Wall -Wextra -Werror -fPIE -pie -Wl,-z,relro,-z,now \
  -I"$sysroot/usr/include/glib-2.0" -I"$sysroot/usr/lib/glib-2.0/include" \
  "$base/bridge.c" -lluna-service2 -lglib-2.0 -o "$output"
