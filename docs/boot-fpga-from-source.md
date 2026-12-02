# Plan: build the boot loader and FPGA from source

Status: **plan, not implemented.**

The SD image still boots the vendor `BOOT.BIN` from MicroPhase v0.39, which contains:

- FSBL;
- the FPGA bitstream;
- U-Boot from 2016.

Everything after U-Boot is built from source.

This plan replaces those three binaries with builds from pinned sources. It has two aims:

1. **Modernise the boot chain.** U-Boot 2016.07 becomes ADI's 2025.1 tree, and the HDL becomes `hdl_2026_r1`.
2. **Close the main release blocker.** The vendor binaries need a corresponding-source and redistribution review before a binary release (see [licensing](licensing.md)).

## Current state

| Part | Today | Source we know |
| --- | --- | --- |
| FSBL | vendor `fsbl.elf` in v0.39 `BOOT.BIN` | generated from the HDL hardware handoff |
| FPGA | vendor `system_top.bit` | `plutosdr-fw` 9e90bce → HDL `065c8f1` plus the MicroPhase patch. A Vivado 2023.2 rebuild reproduced the configuration payload exactly (`05f2b070…`, see [licensing](licensing.md)) |
| U-Boot | vendor `u-boot.elf` | `plutosdr-fw` 9e90bce → U-Boot `90401ce` plus the MicroPhase patch |

`configs/edge.lock.json` already pins a newer ADI integration (`plutosdr-fw` 3b68956, with its HDL and U-Boot commits, Vivado 2025.1). It was used only for the kernel.

## Other projects

- **ADI `plutosdr-fw` master (next v0.40):**
  - U-Boot `adi-xlnx-u-boot-2025.1-y`, HDL `hdl_2026_r1`, Vivado 2025.1;
  - Buildroot `adi-2026.02-y` with the Arm GNU external toolchain, which also builds U-Boot and Linux.
- **Tezuka (F5OEO):**
  - U-Boot 2025.01 built from source, with custom patches (for example, environment in SPI flash during SD boot);
  - E200 support uses the supplied FSBL and FPGA.
- **m1nl/e200-fw:** E200 branches of ADI HDL, `u-boot-xlnx`, Linux and Buildroot. It rebuilds the E200 HDL with Vivado 2023.2. No activity since October 2025.

## Steps

Each step is a separate PR and keeps the SD boot path. QSPI is never written, so a failed boot is recovered through the serial console (see `docs/recovery.md`). The hardware-lab procedure is the same as for the current images.

1. **Reproduce the vendor parts from source** (no functional change).
   - Rebuild FSBL, bitstream and U-Boot from the v0.39 pins and the MicroPhase patches.
   - Compare each with the vendor payload: the FPGA payload hash, and the FSBL and U-Boot loadable segments.
   - Assemble `BOOT.BIN` with `bootgen` and boot it.
   - This alone settles the corresponding-source question for the release.
2. **Modern U-Boot.**
   - Port the E200 board to ADI `adi-xlnx-u-boot-2025.1-y`: device tree, defconfig, and SD/FIT boot as today.
   - Use m1nl's and Tezuka's patches as references.
   - Build it with the Arm GNU 15.2 toolchain already used for userspace.
   - Validate on hardware:
     - serial interrupt (`sd0boot.sh` relies on it);
     - SD boot;
     - the full validation record (warm and cold boot, RX/TX, self-test).
3. **Modern HDL.**
   - Port the E200 project (MicroPhase patch on the ADI `pluto` project, AD9361 CMOS/LVDS interface, EMIO GPIOs including PHY reset 68 and the AD5660 reference DAC) to `hdl_2026_r1` with Vivado 2025.1.
   - Require timing closure.
   - Repeat the RF validation (RX 24 MS/s, TX streams, ADS-B single frames), because the DMA and interface cores change.
4. **Packaging and release.**
   - Replace `configs/vendor-v039-artifacts.json` inputs with the built artifacts.
   - Add the HDL, U-Boot and FSBL sources to `source-materials`.
   - Update [licensing](licensing.md) and the release checklist.

## Infrastructure

- **Vivado / Vitis 2025.1** (2023.2 for step 1):
  - The free ML Standard edition covers the Zynq-7020.
  - The installation is about 100 GB and its licence terms do not allow putting it in a public container image. It has to be installed on the self-hosted `e200-build` runner.
  - A separate manual workflow (`fpga-build.yml`, self-hosted only) would publish the bitstream, the hardware handoff (`.xsa`) and the FSBL as build inputs, keyed by HDL commit and Vivado version.
- **U-Boot:** needs only the cross toolchain and can run on GitHub-hosted runners like the rest of the build.

## Decisions needed

- Whether Vivado can be installed on `e200-build`, which version, and who accepts the AMD licence.
- Which HDL base to port first: m1nl's E200 branch (already working with Vivado 2023.2) or a direct port to `hdl_2026_r1`.
- Whether step 1 (bit-for-bit reproduction) must come first, or step 2 (U-Boot) may proceed in parallel. U-Boot does not depend on Vivado.
