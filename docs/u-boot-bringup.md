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

## Steps 6 and 7: our SPL in place of the FSBL (2026-12-05)

The experiment card in the board (previously image `5815b7e0…`) was written in
the board and read back as test image `a7309cad…`: image `5815b7e0…` with three
FAT files changed. `BOOT.bin` is our SPL (`boot.bin` SHA256 `a492eb28…`,
130800 bytes) instead of MicroPhase's, `u-boot.img` (`9153d36e…`) is added, and
`uEnv.txt` runs `imxtract` and `fpga loadb` to program the FIT bitstream in
full before `bootm` (see below). No MicroPhase file is in `BOOT.bin`; the
bitstream comes only from the FIT.

| Check | Result |
| --- | --- |
| SPL | `U-Boot SPL 2026.10`, silicon v3, boots U-Boot from MMC1 |
| U-Boot | 512 MiB, 666 MHz CPU, 533 MHz DDR; no Ethernet before the FPGA is loaded (expected) |
| Memory test | `mtest 0x00100000 0x1d000000 0 1` (463 MiB, alternative test): 0 errors |
| FPGA | Full load by `fpga loadb`; in Linux `LVL_SHFTR_EN=0xF`, `FPGA_RST_CTRL=0` |
| Device tree, PS clocks | Same as step 5: FIT DTB plus MAC and initrd; clocks identical to the baseline |
| Linux | Self-test PASS; Ethernet 1000/full; `dmesg` only the known messages |
| Native RX 24 MS/s, 60 s | 23.83 MS/s after 1 s, no overflow |
| Native TX 20 MS/s, 60 s | 19.88 MS/s, no underflow; gaps only in the first 35 ms |
| Reboots | 10 of 10 automatic reboots from Linux: SPL banner, 512 MiB, login after 16 s, iiod running, 1 Gbit/s |
| Native RX 23 / 24 MS/s, 10 min each | 22.983 / 23.983 MS/s, no overflow |
| Legacy RX 23 MS/s, 10 min | 23.001 MS/s, no overflow |
| Native TX 20 MS/s, 10 min | 19.988 MS/s, no underflow; gaps only in the first 35 ms |
| Legacy TX 9.14 MS/s, 10 min | No gaps, no underflow |

The 10-minute runs used the same script as the
[2026-12-04 validation](validation-2026-12-04.md) and gave the same results. Reboots from Linux reset the PS and rerun the boot ROM, SPL and DDR setup.
Physical cold boots (power removed) were done in step 8, on the release image.

## The SD U-Boot loads the bitstream with `fpga loadb`

`bootm` in U-Boot 2026.10 programs a FIT bitstream as a **partial** bitstream
whenever it is smaller than the device. On Zynq that is the only test
(`fpga_is_partial_data()` compares the length with the xc7z020 size). Our
`system_top.bit` is compressed: 2.4 MB against 4.0 MB. A partial load skips
the `PROG_B` pulse that clears the PL, and leaves the PS–PL level shifters as
they are. (U-Boot prints `post config was not run` after every load, full or
partial; our SPL already runs `ps7_post_config`.)
`compatible = "u-boot,fpga-legacy"` does not help here: only SPL FIT loading
and the ZynqMP driver read it, not `bootm` on Zynq. #62 tried this; the
candidate image still showed `Programming partial bitstream`.

`fpga loadb` always does a full load. The SD `uEnv.txt` therefore extracts
`fpga@1` with `imxtract`, loads it with `fpga loadb`, and boots `config@1`, a
FIT configuration with the same kernel, ramdisk and device tree but no FPGA.
`config@0`, which keeps the FPGA, stays the default for the MicroPhase U-Boot
in the QSPI recipe. The test card in steps 6–7 already loaded the FPGA with
`fpga loadb`, but it booted `config@0`, so `bootm` then loaded it again as
partial.

After a warm reboot the PL still holds the previous design. Loaded as partial
on top of it, Linux hung in two warm reboots out of about a dozen, both times
right after `ledtrig-cpu`, with no output and the UART dead. Only removing
power recovered the board. After a power-on the PL is empty and the partial
load did no harm. With `fpga loadb` there was no hang in 10 warm reboots and 5
cold boots (step 8).

## Step 8: the release image (2026-12-05)

The candidate image from the release build of #63 (commit `2988981`,
`e200-sd.img` SHA256 `e7d52a9b…`), written to the experiment card and read
back. It boots with the pinned SPL and U-Boot and loads the FPGA with
`fpga loadb`, as described above.

| Check | Result |
| --- | --- |
| Boot | SPL and U-Boot 2026.10; `fpga@1` loaded with `fpga loadb`, no partial load; `config@1` booted |
| FPGA after boot | `LVL_SHFTR_EN=0xF`, `FPGA_RST_CTRL=0` |
| Self-test | PASS |
| Native RX 23 / 24 MS/s, 10 min each | 22.983 / 23.983 MS/s, no overflow |
| Legacy RX 23 MS/s, 10 min | 23.001 MS/s, no overflow (see below) |
| Native TX 20 MS/s, 10 min | 19.988 MS/s, no gaps; underflow counter 1 only at the end of the stream, as in earlier runs |
| Legacy TX 9.14 MS/s, 10 min | 9.152 MS/s, no gaps; same end-of-stream underflow |
| Warm reboots | 10 of 10: SPL banner, 512 MiB, login after 15 s, iiod running, 1 Gbit/s |
| Cold boots (power removed) | 5 of 5: full FPGA load, 512 MiB, login after 16 s, iiod running, 1 Gbit/s |

In the first series the legacy RX run stopped after about 30 s
(`Unable to refill buffer: Broken pipe`), and the board appears to have
restarted at that point: its SSH key, kept in RAM, was gone at the end of the
series. The UART was not being recorded, so the cause is unknown. The U-Boot
watchdog is off. The legacy RX run passed on its own, and the whole series
passed again with the UART recorded throughout: no restart, uptime continuous
for 66 minutes.
