# E200 FPGA project

The E200 bitstream is built from an HDL project owned by this repository, on
top of the open ADI HDL. No MicroPhase HDL is used.

- Base: `analogdevicesinc/hdl` at the `plutosdr-fw` pin, see
  `configs/fpga.lock.json`.
- `patches/fpga/0001-e200-own-project.patch`: our `projects/e200`
  (`system_project.tcl`, `system_bd.tcl`, `system_top.v`,
  `system_constr.xdc`, `Makefile`), derived from ADI's `projects/pluto`
  (ADIBSD) and configured from the public E200 schematic
  `ANT-E200_Public.pdf`.
- Licenses: ADI files keep their ADIBSD headers; our files are
  `GPL-3.0-or-later`. `configs/hdl-provenance.json` records the origin and
  license of every added file, and `scripts/fpga/check-provenance.py` checks it
  together with the SPDX headers (`python3 scripts/fpga/check-provenance.py .`).

The patch series is applied by `scripts/fpga/fpga-build.sh` after the patches
listed in the lock file. The resulting bitstream may be published: every input
file has a known copyright holder and license.

## v1 scope

- 2R2T AD9361, 16-bit IIO, unchanged register map.
- RX FIR decimate-by-8 on RX1; TX FIR interpolate-by-8 on TX1.
- ADI `axi_tdd`, Ethernet through GMII-to-RGMII, SD/QSPI/I2C/UART boot.
- No external 10 MHz/GPSDO control block. The `microphase,ad5660` node must be
  removed from the device tree before booting this bitstream; nothing answers
  at `0x43c00000`.

## Validation status

First build: not yet run. The project is the result of Phase 1 of issue #78.

## First build (run 49259937608, 2026-12-14)

Vivado 2023.2 on `heymman`, ADI HDL `065c8f18` plus
`0001-e200-own-project.patch`, no vendor patch. Build time 1455 s.

| Resource | v0.39 vendor | our project | Delta |
| --- | ---: | ---: | ---: |
| LUT | 12,710 | 11,988 | -722 |
| Registers | 22,033 | 21,362 | -671 |
| DSP | 72 | 72 | 0 |
| BRAM tiles | 2 | 2 | 0 |
| WNS | +0.248 ns | +0.248 ns | unchanged |
| WHS | +0.026 ns | +0.040 ns | +0.014 ns |

Timing is met with no failing endpoints. The configuration payload is
`b3952afb…`, different from v0.39 (`05f2b070…`) as expected: the VCXO block is
gone and this is a different project. The bitstream stays on the runner in
`~/fpga-builds/49259937608` until the hardware test.

Provenance check: 5 HDL files, all under `projects/e200`, all with an
allowlisted SPDX identifier and one matching entry in
`configs/hdl-provenance.json`.

## Hardware validation (2026-12-14, E200)

Bitstream from run `49259937608` (`60da2779…`), loaded with `loadx` and
`fpga loadb` on a powered E200. Boot used the board's `e200.itb` with
`bootm 0x02080000#config@1` and
`initcall_blacklist=lpf1600_driver_init`: the vendor device tree still has
`/mp5660`, and the `microphase,ad5660` driver writes to `0x43c00000` at probe,
which does not exist in this bitstream and hangs the boot. The kernel is
6.12.121 and the device tree is the stock `adi,ad9364` (1R1T), so only RX1 is
exposed even though the FPGA packs four channels.

Internal TX->RX loopback, DDS tone at 30.72 MS/s, RX1 I/Q:

| Input | RX rate | RMS | Peak | Level |
| --- | ---: | ---: | ---: | ---: |
| 5 MHz | 30.72 MS/s bypass | 1024 | 5.0025 MHz | -25.9 dBFS |
| 5 MHz | 3.84 MS/s decimated | 5.25 | 1.53 MHz | -94.5 dBFS |
| 100 kHz | 3.84 MS/s decimated | 511.8 | 97.5 kHz | -31.8 dBFS |

The 5 MHz stopband tone is suppressed by about 69 dB in decimation mode and the
100 kHz tone passes. `cf_axi_adc 79020000.cf-ad9361-lpc: ADI AIM (10.03.)`
probes, and the IIO core reports `in_voltage_sampling_frequency_available`
`30720000 3840000`, so the /8 decimation path is present.

RX2 is not validated yet: it needs the `adi,ad9363a` dual-RX device tree inside
a rebuilt FIT. That will be part of the release image work.

One capture of the decimated 5 MHz case came back all zero because the cyclic
DDS writer had not started yet; a repeated capture produced the table above.

## Dual-RX hardware validation (2026-12-14)

Second bitstream (`49284162455`, payload `492b98d3…`, RX2 FIR included),
booted with the dual-RX device tree (`adi,ad9363a`) in a FIT. `cf-ad9361-lpc`
exposes **4 channels**; internal TX->RX loopback, DDS tones:

| Input | RX rate | RX1 | RX2 | Lag |
| --- | ---: | ---: | ---: | ---: |
| 5 MHz | 30.72 MS/s bypass | -24.7 dBFS | -24.7 dBFS | 0 |
| 5 MHz | 3.84 MS/s decimated | -94.7 dBFS | -94.7 dBFS | 0 |
| 100 kHz | 3.84 MS/s decimated | -31.8 dBFS | -31.8 dBFS | 0 |

Both channels reject the 5 MHz stopband tone by about 70 dB and pass 100 kHz,
with identical amplitude and zero sample lag. Driving **only TX2** (channels 2/3
of the DDS buffer) produced RMS 1024 on RX2 and 0.0 on RX1, proving that RX2 is
an independent ADC/FIR/cpack path and not a copy of RX1.
