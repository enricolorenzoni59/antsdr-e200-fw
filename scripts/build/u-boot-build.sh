#!/bin/sh
# Build U-Boot and SPL (boot.bin) for the E200 from a pinned source tree.
# Usage: u-boot-build.sh SOURCE OUTPUT   (CROSS_COMPILE from E200_CROSS_COMPILE)
# SOURCE is a clean checkout at the commit in configs/u-boot.lock.json; it is
# copied, never modified. Writes boot.bin, u-boot.img, u-boot.bin, u-boot.elf,
# config and SHA256SUMS to OUTPUT.
set -eu
project=$(cd -- "$(dirname -- "$0")/../.." && pwd)
source=$1
output=$2
board=$project/board/antsdr-e200/u-boot
cross=${E200_CROSS_COMPILE:?set E200_CROSS_COMPILE}
jobs=${E200_JOBS:-2}
expected=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$project/configs/u-boot.lock.json")
actual=$(git -C "$source" rev-parse HEAD)
[ "$actual" = "$expected" ] || { echo "U-Boot source is $actual, expected $expected" >&2; exit 1; }
git -C "$source" diff --quiet HEAD || { echo 'U-Boot source tree has local changes' >&2; exit 1; }

build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
git -C "$source" archive HEAD | tar -x -C "$build"
# U-Boot builds board/xilinx/zynq/<device tree>/ps7_init_gpl.c with its warning exceptions.
mkdir -p "$build/board/xilinx/zynq/zynq-e200"
cp "$board/ps7_init_gpl.c" "$board/ps7_init_gpl.h" "$build/board/xilinx/zynq/zynq-e200/"
# The Vivado-generated file uses old-style declarations; U-Boot's exception only
# drops -Wstrict-prototypes, not -Werror=strict-prototypes. Silence it for this
# one file in the build copy; the committed source stays unmodified.
printf '%s\n' 'CFLAGS_$(hw-platform-y)/ps7_init_gpl.o += -Wno-strict-prototypes' \
    >> "$build/board/xilinx/zynq/Makefile"
cp "$board/e200.env" "$build/board/xilinx/zynq/e200.env"
cp "$board/zynq-e200.dts" "$build/arch/arm/dts/"

export SOURCE_DATE_EPOCH=$(git -C "$source" log -1 --format=%ct)
export KBUILD_BUILD_USER=e200-builder KBUILD_BUILD_HOST=reproducible
make -C "$build" -s CROSS_COMPILE="$cross" xilinx_zynq_virt_defconfig
(cd "$build" && TMPDIR="$build" ./scripts/kconfig/merge_config.sh -m .config "$board/e200.config" >/dev/null)
make -C "$build" -s CROSS_COMPILE="$cross" olddefconfig
# Kconfig silently drops settings it cannot apply; insist on every line of the fragment.
# A disabled option may also be absent when its dependencies are off.
grep -E '^(CONFIG_|# CONFIG_)' "$board/e200.config" | while IFS= read -r line; do
    case $line in
        '# '*)
            option=${line#'# '}
            option=${option%% *}
            if grep -q "^$option=" "$build/.config"; then echo "Not disabled: $option" >&2; exit 1; fi ;;
        *)
            grep -qxF "$line" "$build/.config" || { echo "Not applied: $line" >&2; exit 1; } ;;
    esac
done
make -C "$build" -s CROSS_COMPILE="$cross" -j"$jobs"

mkdir -p "$output"
cp "$build/spl/boot.bin" "$build/u-boot.img" "$build/u-boot.bin" "$build/u-boot.elf" "$output/"
cp "$build/.config" "$output/config"
(cd "$output" && sha256sum boot.bin u-boot.img u-boot.bin u-boot.elf config > SHA256SUMS 2>/dev/null \
    || shasum -a 256 boot.bin u-boot.img u-boot.bin u-boot.elf config > SHA256SUMS)
cat "$output/SHA256SUMS"
