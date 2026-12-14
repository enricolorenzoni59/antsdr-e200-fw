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
