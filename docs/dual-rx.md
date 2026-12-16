# Dual RX (2R2T) on the E200

Status: **experimental**, not part of the published image.

## What changes

The E200 FPGA packs four channels into the ADC/DAC DMA. Whether the kernel
enables RX2/TX2 is decided by the device tree at probe time:

| Device tree | `compatible` | Channels |
| --- | --- | --- |
| `zynq-e200.dtb` (default) | `adi,ad9364` | RX1 I/Q, TX1 I/Q |
| `zynq-e200-dual-rx.dtb` | `adi,ad9363a` + `adi,2rx-2tx-mode-enable` | RX1/RX2 I/Q, TX1/TX2 I/Q |

The `adi,ad9364` compatible forces `rx2tx2 = false` in `ad9361.c` even if the
`adi,2rx-2tx-mode-enable` property is present, which is why the published
single-RX image exposes two channels.

There is no runtime switch. The mode is read once in `ad9361_of_get_bool()`
during probe; the IIO channel layout is fixed when the device is registered.
Changing mode means booting with the other device tree.

## Building the variant

The kernel build already produces both device trees:

```
make ... xilinx/zynq-e200.dtb xilinx/zynq-e200-dual-rx.dtb
```

The bundled `patches/linux/0004-e200-dual-rx-variant.patch` adds
`zynq-e200-dual-rx.dts`; `patches/linux/0006-e200-drop-vcxo-node.patch`
removes the VCXO nodes that no longer exist in the project-owned bitstream.

To boot it, put `zynq-e200-dual-rx.dtb` in the FIT in place of the single-RX
`fdt@1`. The FPGA bitstream does not change: the same 2R2T bitstream serves
both modes.

## Qualification

The dual-RX path still needs the full hardware record: four-channel capture,
RX1/RX2 amplitude and delay comparison, decimation rejection on both channels,
10-minute streams, cold boots and client compatibility. Until then, treat it
as a development variant.

## Power and bandwidth

- Both receive paths and both transmit paths are active; expect more power and
  heat than 1R1T.
- Four channels double the sample bytes when both RX are streamed. At
  30.72 MS/s that is about 246 MB/s, above a 1 GbE link.
- The E200 `tx_amp_en` line is tied high, so TX2 is enabled together with TX1.
- Disabling RX2 scan elements at runtime saves DMA/network traffic but not the
  AD9361 power, because the chip remains in 2R2T until reboot.
