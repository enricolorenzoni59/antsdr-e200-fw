# ANTSDR E200 community firmware

Modern Linux firmware for **ANTSDR E200**, with libiio network streaming and a
Docker build that assembles a complete microSD image. Independent community project.

**Developer preview:** this candidate runs ADI Linux **6.12.122** (ADI base
`b486fe824008` + stable, GCC 15), **Buildroot 2026.11** (Arm GNU 15.2.rel1,
profile `iq24-bash`) and native **libiio/iiod 1.1.0** (upstream `main`
`019b292e`, with the E200 iiod patches) throughout the firmware, including local
tools and libad9361. Legacy network clients remain supported. The old library,
v0 ABI shim and recovery daemon are removed.

The Linux 6.12.120 image passed these checks:

- SD write/readback and automatic boot after a physical power cycle;
- local self-tests;
- 10-minute native RX at 23 and 24 MS/s and legacy RX at 23 MS/s;
- 10-minute native and legacy TX streams, plus single-frame and burst-tail
  delivery.

The 6.12.122 candidate on the own FPGA bitstream passed the local self-test,
native RX at 24 MS/s for 120 s without overflow, 2R2T 4-channel soak at
3.84 MS/s for 10 minutes, boot-time 2R2T selection and dual-RX loopback, native
TX at 20 MS/s and legacy TX at 9.14 MS/s for 60 s each without underflow while
streaming, and internal TX→RX loopback; see
[the validation record](docs/validation-2026-12-16-kernel-6.12.122.md).
A 600 s 1R1T native RX run at 24 MS/s with one persistent context measured
23.999 MS/s with 0 errors and overflow 0 at +3 s and +595 s; 600 s native TX
at 20 MS/s and legacy 0.26 TX at 9.14 MS/s had no underflow while streaming
(end-of-stream idle bit at the final poll). Physical cold boot passed on
2026-12-17 (automatic boot, 1000 Mb/s Ethernet, 2 RX channels, iiod, clean dmesg,
22/22 self-test). TX RF-gap measurement with a receiver and a full authenticated
new-SSH-session RX overflow re-test remain pending.

At 24 MS/s the board CPU is at its limit: new SSH sessions or libiio contexts
during RX can cause overflow, so connect before capture or use 23 MS/s. See the
[latest validation record](docs/validation-2026-12-04.md) and
[release status](docs/release-status.md).

## Quick quick start: prebuilt image

Published images will be listed under [GitHub Releases](https://github.com/enricolorenzoni59/antsdr-e200-fw/releases).
For a published preview: download `e200-sd.img.xz`, `e200-flash.py` and
`SHA256SUMS` and verify the checksums. Flash the whole card, for example
`sudo python3 e200-flash.py --image e200-sd.img.xz --target /dev/sdX --configuration 1r1t`
(`--configuration 2r2t` for dual RX; on macOS use `/dev/diskN`). The image is
self-contained: this project's U-Boot SPL/U-Boot 2026.10, Linux and the own
FPGA bitstream on ADI HDL, with no vendor HDL. Change mode later by editing
`e200_2r2t=0` or `1` in `/e200.cfg` on the `E200BOOT` volume and rebooting.
Each release includes `QUICKSTART.md`, its exact source commit and qualification status.
Release drafts are maintainer review packages; a successful build is not a hardware test.
See [draft release preparation](docs/release-draft.md). No binary release is cleared yet.

## Quick start: build from source

Use **Linux x86-64**, Git and a running Docker engine, as a non-root user.
Allow at least **8 GiB RAM, 70 GiB free disk**, Internet access and several hours
for the first build. On macOS/Windows, use a Linux x86-64 build machine or VM.

```sh
git clone https://github.com/enricolorenzoni59/antsdr-e200-fw.git && cd antsdr-e200-fw
./build.sh
```

The script builds its Docker images, fetches pinned sources, compiles
Linux/userspace/iiod, runs native checks and packages the SD. It requires the
project FPGA bitstream at `work/release/own-fpga/system_top.bit`: build it with
`scripts/fpga/fpga-build.sh` (Vivado image) or pass an existing
`e200-system_top.bit` from a release with `E200_FPGA_BIT=/path/to/system_top.bit`.
It requests sudo for Docker only when needed; packaging itself does not run Vivado.

**Output:** `build/image.raw`, with `build/image.raw.sha256`.
Detailed manifests remain under `work/release/package/`.
Logs stay under `work/release/`. The script builds files; writing a card is a
separate step. Use a fresh work directory for a new build; see
[build/resume instructions](docs/release-build.md).

## Write the microSD

Unmount the card's mounted partitions first. Replace `/path/to/your/microsd`
with the **whole microSD device**, not a partition or directory. This erases the
selected card; keep the original recovery card intact.

```sh
sudo dd if=build/image.raw of=/path/to/your/microsd bs=1M conv=fsync status=progress
```

This command is for Linux. After it finishes, eject the card safely and follow
[the E200 SD boot and recovery instructions](docs/recovery.md).

## Firmware comparison

Other project versions checked **2026-09-28**; this project's native-IIO migration
is described separately below. These projects serve different purposes;
this is a source/build comparison, not a performance ranking or binary audit.

| Firmware | Main purpose | Linux | Userspace | Boot / FPGA |
| --- | --- | --- | --- | --- |
| **This project, current candidate** | IIO IQ streaming; initial scope single RX | ADI **6.12.122**, GCC 15 | **Buildroot 2026.11**, Arm GNU 15.2.rel1, profile `iq24-bash`; native libiio/iiod **1.1.0** (upstream main `019b292e` + E200 iiod patches), libad9361 v1 API port | U-Boot SPL + U-Boot **2026.10** built from source; own `projects/e200` bitstream on ADI HDL; boot-time 1R1T/2R2T via FAT `/e200.cfg` (single RX default); SD flash tool `e200-flash.py`; rootfs in RAM |
| [MicroPhase IIO / v0.39](https://github.com/MicroPhase/antsdr-fw-patch) | Original Pluto-derived ANTSDR firmware | ADI **6.1.0** | **Buildroot 2023.02.5**, libiio 0.26 | Vendor U-Boot **2016.07** + FSBL; IIO FPGA |
| [m1nl/e200-fw](https://github.com/m1nl/e200-fw) | Modernized E200 IIO firmware | ADI **6.1.70** | **Buildroot 2025.05.2**, libiio 0.26 | U-Boot **2016.07** + FSBL; rebuilds E200 HDL with Vivado 2023.2 |
| [Tezuka / E200 profile](https://github.com/F5OEO/tezuka_fw) | Multi-board SDR, IIO, Maia-SDR and dashboard | ADI **6.12.77** | **Buildroot 2026.02**, integrated SDR apps | U-Boot **2025.01**; supplied E200 FSBL/FPGA, SD boot |
| [MicroPhase UHD](https://github.com/MicroPhase/antsdr_uhd) | UHD host applications | **5.2.28** | **Buildroot 2020.02.8**, UHD device firmware | U-Boot **2016.07** + FSBL; different UHD FPGA |
| [OpenWiFi, Buildroot path](https://github.com/open-sdr/openwifi) | FPGA-based **802.11 Wi-Fi** | ADI **6.12.0** source pin | **Buildroot 2025.02.11**, OpenWiFi drivers/tools | Xilinx U-Boot **2024.01 / 2024.2**, SPL; Wi-Fi FPGA |
| [MicroPhase PYNQ](https://github.com/MicroPhase/antsdr-pynq) | Python/Jupyter and FPGA overlays | PetaLinux **2022.1** recipe; exact kernel unverified | PYNQ image/Jupyter; exact rootfs version unverified | E200 BOOT.BIN with FSBL/U-Boot; overlay workflow |

Our changes are the modern kernel/rootfs, patched IIO transport, own FPGA
bitstream on ADI HDL, bootloader built from source, boot-time 1R1T/2R2T
selection, SD flash tool, Docker image assembly and automated checks. **No
vendor boot or FPGA binary is used.** Tezuka already offers E200 release
packages and a newer boot stack; our scope focuses on the documented IIO
transport and qualification procedure.
UHD, OpenWiFi and PYNQ have different application stacks and are not drop-in IIO
replacements. [Pinned sources and comparison details](docs/firmware-comparison.md).

## Scope and operation

The native-IIO image sustained **24 MS/s, single RX, I16/Q16** for 10 minutes per
client, without detected DMA overflow after the first startup second. Client
pause/kill/reconnection recovery passed for both libraries. Opening a new SSH
session during capture reproduced DMA overflow with both clients. Light
commands over a connection established beforehand passed a ten-minute native RX
test with 19 timed diagnostics (23.998402 MS/s, no detected DMA overflow).
Connect before capture; other concurrent workloads remain unqualified.
[SSH investigation and rejected tuning candidates](docs/ssh-rx-investigation-2026-10-27.md).
Use 32 kernel buffers:
native libiio 1.0 requests **262,144 samples (1 MiB)**; legacy 0.26 requests
**2,097,152 samples (8 MiB)**. Legacy 1 MiB requests overflowed at that rate.
Client recovery and final reconnections also passed. See the exact image hash
and remaining checks in [qualification status](docs/release-status.md).
TX and QSPI flashing are outside the initial release scope.

## Choose 1R1T or 2R2T

The image contains both device trees. The default is **single RX** (1R1T,
`adi,ad9364`): `cf-ad9361-lpc` exposes RX1 I/Q only. To enable **dual RX**
(2R2T, `adi,ad9363a`), edit one line on the FAT partition and reboot:

```text
/e200.cfg:  e200_2r2t=1
```

No reflash and no runtime driver switch: the mode is read from the device tree
at probe. The dual-RX path is experimental until it passes the four-channel
qualification. `scripts/flash/e200-flash.py` writes the image, verifies it and
sets the configuration:

```sh
sudo python3 e200-flash.py --image e200-sd.img.xz --target /dev/sdc --configuration 2r2t
```

Tradeoffs (power/heat, 8 bytes/sample, TX2) and the manual procedure are in
[flash and RX mode](docs/flash.md).

## Single RX and dual RX (2R2T)

The published image boots the `adi,ad9364` **single-RX** device tree:
`cf-ad9361-lpc` exposes two channels (RX1 I/Q), `cf-ad9361-dds-core-lpc` two
TX channels, and RX2/TX2 stay disabled on the AD9361/AD9363.

The FPGA is **2R2T-capable** (four channels packed into the ADC/DAC DMA), and
the source tree also builds `zynq-e200-dual-rx.dtb`, which uses
`adi,ad9363a` plus `adi,2rx-2tx-mode-enable` and exposes all four channels.
That variant is experimental and is **not** part of the published image.

The mode is selected **at probe time from the device tree**. There is no sysfs
attribute, libiio call or bash command that switches 1R1T and 2R2T on a running
system: changing it requires booting a different DTB/FIT (a reboot).

| | 1R1T (default) | 2R2T (experimental) |
|---|---|---|
| IIO channels | RX1 I/Q, TX1 I/Q | RX1/RX2 I/Q, TX1/TX2 I/Q |
| Data per sample | 4 bytes (I16/Q16) | 8 bytes when both RX are streamed |
| AD9361 power/heat | lower | higher, both RX and TX paths active |
| TX2 | off | active; the E200 `tx_amp_en` is tied high |
| Runtime switch | no | no |
| Use case | single-channel IIO/ADS-B | dual RX, diversity, MLAT |

RX2 can be left out of a stream at runtime (disable the `scan_elements` of
channels 2/3), but that only saves DMA/network traffic: the chip stays in 2R2T
until the next boot with the single-RX device tree.

Developers can build the dual-RX variant and package it in a FIT; see
[dual RX](docs/dual-rx.md). Do not expect RX2 in the published image until the
four-channel path has passed the same hardware qualification.

Development defaults: **192.168.1.10**, SSH **root/analog**, unauthenticated IIO.
Use a trusted receiver LAN and preserve the original recovery card.

## How to change the IP

Edit `board/antsdr-e200/rootfs-overlay/etc/network/interfaces`.
For a **static IP**, use the following, replacing the address and netmask for
your network (optionally add `gateway YOUR_GATEWAY_IP`):

```text
auto lo
iface lo inet loopback

auto eth0
iface eth0 inet static
    address 192.168.1.20
    netmask 255.255.255.0
```

For **DHCP**, replace the file contents with:

```text
auto lo
iface lo inet loopback

auto eth0
iface eth0 inet dhcp
```

DHCP requires a server on the connected network; there is no configured static
fallback. Find the assigned address in your router's leases or through UART
with `ip -4 addr show dev eth0`.

Make the change in a fresh checkout/build tree, run `./build.sh` successfully,
then write the **new** `build/image.raw` to the whole microSD and reboot from it.
Editing `/etc/network/interfaces` on the running E200 is temporary because the
rootfs lives in RAM. A failed rebuild can leave an old image on disk.
The `profile/rootfs/` path used by `antsdr-e200-stream1090` is not read by
this repository.

[Clients](docs/clients.md) · [Build details](docs/release-build.md) ·
[Qualification](docs/release-status.md) · [IIO migration](docs/libiio-migration.md) · [Recovery](docs/recovery.md) ·
[Licensing](docs/licensing.md)

Original project code: **GPL-3.0-or-later**. Third-party components retain their
licenses; see [license scope](LICENSING.md) and [full GPLv3 text](LICENSE).
