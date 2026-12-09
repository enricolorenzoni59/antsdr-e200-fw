# Spike: E200 on ADI linux-6.18.y

Source-level feasibility spike for moving the E200 from the current
`xlnx/release/v6.12.y-2026r1` base to ADI `linux-6.18.y` (6.18.31).

This is **not** a release candidate and makes no hardware claim. It builds only
the kernel and DTB, outside the normal Docker release pipeline.

## Base

| Item | Value |
| --- | --- |
| Repo | `https://github.com/analogdevicesinc/linux.git` |
| Branch | `linux-6.18.y` |
| Commit | `6c1de6e6aa8cf45b3b3dba510ad0f72df7c61618` |
| Makefile | 6.18.31 |

## Patch port

| Patch | 6.18 status |
| --- | --- |
| `0001-e200-device-tree.patch` | ported: 6.18 renamed `zynq.dtsi` to `zynq-7000.dtsi` and dropped the unused `adi,ad9361.h` bindings include |
| `0002-e200-reference-clock.patch` | ported: Kconfig/Makefile context changed |
| `0003-ulpi-select-usb-phy.patch` | dropped: 6.18 already has the needed ULPI dependency |
| `0004-e200-dual-rx-variant.patch` | applies unchanged |
| `0005-iio-dmaengine-drain-tx.patch` | ported: 6.18 made `iio_dmaengine_buffer_abort()` static and removed the legacy cyclic #ifdef |
| experimental page-backed RX | not included: opt-in experiment, needs a separate port |

## Build result

The source port builds on GitHub Actions (`Spike Linux 6.18`, run
`48305744089`): `zImage` 4.885 MB and `zynq-e200.dtb` 18.5 KB. This proves the
board DTS and the E200-specific patches can be ported; it does **not** prove
that the result can stream IQ, because the ADI AD9361/cf_axi stack is absent.

## Build

On Linux x86-64 with an ARM cross compiler:

```sh
sudo apt-get install -y gcc-arm-linux-gnueabihf make bc bison flex libssl-dev libelf-dev
JOBS=4 ./spike/linux-6.18/build.sh
```

Outputs stay under `spike/linux-6.18/work/linux/`; only `zImage` and the DTBs
are relevant for a first boot test.

## Key finding: the ADI driver stack is missing

The E200 does not use a mainline AD9361 driver. `ad9361.c`,
`ad9361_conv.c`, `ad9361_ext_band_ctrl.c`, `cf_axi_adc_core.c` and
`cf_axi_dds.c` are ADI out-of-tree code present in the ADI 6.12 branch but
absent from mainline `v6.18.67` and `v7.3.8`.

A mainline 6.18 build can therefore compile the board DTS, but it has no
AD9361 PHY and no `cf-ad9361-lpc` / DDS core: RX and TX cannot work. This
spike is useful to size the board-port work, not as a usable firmware base.
A real 6.18 move requires porting the ADI IIO/DMA/clock stack first.

## What success means

A green build only proves that the source port compiles. It does not prove:

- that the kernel boots on the E200;
- that the AD9361, axi-dmac, IIO, macb and QSPI drivers behave the same;
- that the vendor FPGA bitstream remains compatible;
- that RX/TX rates, latency or DMA behaviour are unchanged.

The next step after a green build is a RAM-boot test with the vendor FPGA,
then self-test and short RX/TX runs before any release work.

## Known caveats

- The E200 DTS still uses the 6.12 bindings; 6.18 may warn about deprecated
  properties.
- `zynq_e200_defconfig` is from the 6.12 port; `olddefconfig` may silently
  drop symbols that no longer exist.
- `CONFIG_AD5660_MP` is built from the MicroPhase driver; its code has not
  been reviewed for 6.18 API changes beyond compilation.
