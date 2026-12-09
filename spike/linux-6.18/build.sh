#!/usr/bin/env bash
# Source-level spike: build the E200 board support on top of ADI linux-6.18.y.
# This does not touch the release pipeline or claim hardware qualification.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
work=${1:-$here/work}
src=$work/linux
repo=https://github.com/analogdevicesinc/linux.git
commit=6c1de6e6aa8cf45b3b3dba510ad0f72df7c61618
cross=${CROSS_COMPILE:-arm-linux-gnueabihf-}
jobs=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)}

mkdir -p "$work"
if [ ! -d "$src/.git" ]; then
    git init -q "$src"
    git -C "$src" remote add origin "$repo"
    git -C "$src" fetch -q --depth 1 origin "$commit"
    git -C "$src" checkout -q --detach FETCH_HEAD
fi
test "$(git -C "$src" rev-parse HEAD)" = "$commit" || {
    echo "Unexpected ADI source revision in $src" >&2
    exit 1
}

for patch in "$here"/patches/*.patch; do
    echo "== apply $(basename "$patch")"
    git -C "$src" apply --check "$patch"
    git -C "$src" apply "$patch"
done

echo "== configure"
make -C "$src" ARCH=arm CROSS_COMPILE="$cross" zynq_e200_defconfig
make -C "$src" ARCH=arm CROSS_COMPILE="$cross" olddefconfig

echo "== build"
make -C "$src" -j"$jobs" ARCH=arm CROSS_COMPILE="$cross" zImage dtbs

echo "== outputs"
ls -l "$src/arch/arm/boot/zImage" "$src"/arch/arm/boot/dts/xilinx/zynq-e200*.dtb
