# Boot baseline with MicroPhase's BOOT.bin (2026-12-05)

Reference for [Update U-Boot](https://github.com/enricolorenzoni59/antsdr-e200-fw/issues/58):
what the current boot chain does, so a new one can be compared with it.
Recorded on the test board running the `v0.1.0-dev.5` image (SHA256
`5815b7e0…`), through UART and SSH, with two warm reboots stopped at the U-Boot
prompt. Nothing was written to QSPI or to the SD card.

## Boot chain

1. Boot ROM loads `boot.bin` (MicroPhase v0.39 `BOOT.bin`) from the SD card:
   FSBL, then the FPGA bitstream, then U-Boot.
2. U-Boot `PlutoSDR v0.20-PlutoSDR-dirty-00066-g90401ce9ce-dirty`, built
   2024-12-17 with Linaro GCC 7.3 (ADI `u-boot-xlnx` 2016.07 base, local changes).
3. `preboot` imports `uEnv.txt` (375 bytes, ours) from the SD card. It sets
   `bootcmd` and `uenvcmd` to `e200_sdboot`:
   `fatload mmc 0:1 0x02080000 e200.itb; bootm 0x02080000#config@0`.
4. `bootm` checks the SHA256 of each FIT image, **programs the FPGA again from
   the FIT** (`fpga@1`, the same `system_top.bit`), then starts Linux.

The bitstream in `BOOT.bin` is therefore replaced by the one in the FIT before
Linux starts. Ethernet depends on the FPGA: the GEM reaches the RTL8211F
(MDIO address 1) through a Xilinx GMII-to-RGMII core (MDIO address 8) in the
programmable logic. A boot chain without a bitstream in `BOOT.bin` therefore has
no Ethernet in U-Boot until it programs the FPGA; booting from the SD card does
not need it.

## Changes U-Boot makes to our device tree

Comparing the FIT `fdt@1` (SHA256 `86cf9e2c…`) with `/sys/firmware/fdt` on the
running board, the only differences are:

| Property | Value |
| --- | --- |
| `/axi/ethernet@e000b000/local-mac-address` | `00:0a:35:00:01:22` from `ethaddr` |
| `/chosen/linux,initrd-start`, `linux,initrd-end` | Ramdisk location |

Everything else, including `adi,2rx-2tx-mode-enable` and the DDS
`compatible`, comes from our DTB unchanged. The vendor `adi_loadvals*`
scripts, which edit the device tree and call `saveenv`, do not run with our
`uEnv.txt`; a new boot chain must not run them either.

## MAC address

`ethaddr=00:0a:35:00:01:22`. A valid environment is saved in QSPI at
`0x100000` (size `0x20000`), but `env default -a` gives the same value: it is
the generic Xilinx default compiled into U-Boot, not a per-board address. Other
E200 boards with this firmware probably use the same MAC address. The new boot
chain must give Linux the same address (for example `ethaddr` in its default
environment); a unique address per board is a separate question.

The I2C EEPROM (24C256 at `0x50`) holds no MAC address: its first 256 bytes are
erased (`0xff`) except `E200  v1` at offset `0x64`.

## Hardware as seen by U-Boot and Linux

| Item | Value |
| --- | --- |
| DRAM | 512 MiB at `0x0`, ECC disabled |
| CPU / DDR | ARM 666 MHz, DDR 533 MHz (U-Boot `bdinfo`) |
| PLLs (Linux) | ps_clk 33.333 MHz; ARM PLL 1333.3 MHz; DDR PLL 1066.7 MHz; IO PLL 1000.0 MHz |
| Clocks (Linux) | cpu_6or4x 666.7 MHz; ddr3x 533.3 MHz; ddr2x 355.6 MHz; fclk0 100 MHz; fclk1 200 MHz; fclk2 and fclk3 41.667 MHz; UART 100 MHz; SDIO 50 MHz; QSPI 200 MHz |
| QSPI | Winbond W25Q256, 32 MiB (U-Boot); not exposed to Linux by our device tree |
| SD | `sdhci@e0100000`, 4-bit, 50 MHz |
| Ethernet | Cadence GEM rev `0x00020118` at `0xe000b000`, RTL8211F, `rgmii-id`, 1 Gbit/s full duplex |
| UART | `serial@e0000000`, 115200 baud |
| Kernel command line | `console=ttyPS0,115200 maxcpus=2 root=/dev/ram0 rw rootfstype=ramfs rdinit=/init clk_ignore_unused panic=0 industrialio_buffer_dma.cached_rx=1` |

## Checks for the new boot chain

- Same DRAM size and PLL/clock rates as above (they come from `ps7_init`).
- Same device tree in Linux as the FIT DTB plus only the MAC address and
  initrd properties.
- MAC address `00:0a:35:00:01:22`, Ethernet at 1 Gbit/s full duplex.
- FIT hash checks and FPGA programming as in step 4 of the boot chain.
- No `saveenv` and no QSPI writes in any boot path.
