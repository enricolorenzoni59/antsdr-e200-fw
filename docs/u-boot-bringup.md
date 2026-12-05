# U-Boot 2026.10 bring-up on the E200

Progress of [Update U-Boot](https://github.com/enricolorenzoni59/antsdr-e200-fw/issues/58),
compared with the [boot baseline](boot-baseline.md). All tests so far ran from
RAM: nothing was written to the SD card or QSPI.

## Method: chain-load from the MicroPhase U-Boot

A lab script on the test host reboots the board over SSH, stops the MicroPhase
U-Boot on the UART, sends `u-boot.bin` with `loady` (YMODEM, about 110 s for
1 MB at 115200 baud), checks its CRC32 with `crc32`, turns the caches off and
starts it with `go 0x4000000`. The MicroPhase FSBL has already set up DDR and
clocks and loaded the FPGA, so this tests U-Boot itself. A `reset` returns to
the normal boot.

## Step 4: new U-Boot at its prompt (2026-12-05)

`u-boot.bin` SHA256 `45854c9c…` (U-Boot workflow artifact). Results:

| Check | Result |
| --- | --- |
| Banner | `U-Boot 2026.10 … E200`, GCC 15.2, model `MicroPhase ANTSDR E200` |
| DRAM, CPU, DDR | 512 MiB, 666 MHz, 533 MHz: same as the baseline |
| SD | `mmc info` and `fatls`: same card, files `BOOT.bin`, `e200.itb`, `uEnv.txt` |
| QSPI | `sf probe`: W25Q256, 32 MiB (read only) |
| I2C EEPROM | `E200  v1` at `0x64`, as in Linux |
| Environment | In RAM; `uEnv.txt` imported; `ethaddr=00:0a:35:00:01:22` |
| MDIO | RTL8211F at addresses 0/1, GMII-to-RGMII core at 8 |
| Ethernet in U-Boot | **Not working**: `failed to set tx clock rate 125000000`. The GEM clock comes from the FPGA (EMIO), which U-Boot's clock driver cannot set. Linux prints the same warning and works. Not needed to boot from SD. |

## Step 5: Linux booted by the chain-loaded U-Boot (2026-12-05)

The first attempts found two differences from the old U-Boot, both fixed in the
U-Boot configuration so the SD image stays unchanged:

- With `CONFIG_FIT_SIGNATURE`, U-Boot rejects FIT node names with unit
  addresses (`config@0`, `linux_kernel@1`). Our FIT is not signed; the SHA256 of
  each image is still checked.
- With `CONFIG_TIMESTAMP` or `CONFIG_CMD_DATE`, U-Boot requires a `/timestamp`
  property in the FIT; `e200.itb` has none.

With `u-boot.bin` SHA256 `1137fa45…` from the build without them, on image `5815b7e0…`:

| Check | Result |
| --- | --- |
| FIT | SHA256 of kernel, ramdisk, DTB and FPGA verified |
| Linux | 6.12.120, same command line, 507624 kB memory |
| Device tree | FIT DTB plus `local-mac-address` and initrd, as with the old U-Boot; also `/chosen` `u-boot,version`, `u-boot,bootconf` and `smbios3-entrypoint` (informational) |
| PS clocks | PLLs, CPU, DDR, fclk0–3, UART, SDIO, QSPI identical to the baseline |
| Ethernet | `00:0a:35:00:01:22`, 1000/full |
| `dmesg` | Only the known xuartps, ci_hdrc and regulatory messages |
| Self-test | PASS |
| Native RX 24 MS/s, 60 s | 23.83 MS/s after 1 s, no overflow |
| Native TX 20 MS/s, 60 s | 19.88 MS/s, no underflow; gaps only in the first 35 ms, as before |

## Needed before the SPL steps

U-Boot programs the FIT bitstream as a **partial** bitstream because the FIT
`fpga@1` node has no `compatible` property. It then neither resets the PL nor
enables the PS–PL level shifters (`post config was not run`). This works today
only because the MicroPhase FSBL has already loaded the full bitstream from
`BOOT.bin`. Before booting with our SPL, which loads no bitstream, the FIT needs
`compatible = "u-boot,fpga-legacy"` on the FPGA image (ignored by the old
U-Boot), or the test card must program the FPGA in full mode before `bootm`.
