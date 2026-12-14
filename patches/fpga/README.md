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
  `GPL-3.0-or-later`.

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
