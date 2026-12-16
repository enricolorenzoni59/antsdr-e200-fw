# Hardware validation of the U-Boot 2026.10 boot chain (2026-12-07)

The first image that boots with this project's U-Boot SPL and U-Boot instead of
MicroPhase's `BOOT.BIN` ([#58](https://github.com/enricolorenzoni59/antsdr-e200-fw/issues/58)).
Linux, rootfs, iiod and the FPGA bitstream are the same as in the
[2026-12-04 record](validation-2026-12-04.md). Bring-up details are in
[u-boot-bringup.md](u-boot-bringup.md).

## Image

| Item | Value |
| --- | --- |
| Commit | `957a4aa` (`main`, after #59, #60, #61 and #63) |
| Builds | `release-draft.yml`, GitHub-hosted, draft `v0.1.0-dev.6`; earlier `candidate-build.yml` of the #63 branch at `2988981`, draft `candidate-uboot-fpgaloadb-47553456226` |
| `e200-sd.img` SHA256 | `e7d52a9b01aede4441e2056d543deadf1a9faa3d7afae202d97f8bd33b48615e`, identical in both builds |
| `BOOT.bin` (U-Boot SPL) | `a492eb28c1d3f535ae7447aa495b85cf2962d446893af92ec10a90ac03d98767` |
| `u-boot.img` | `9153d36e2924efc5cfbfa67f417fbba4fe096714910eda5e7f44cb3c45b29d40` |
| U-Boot | v2026.10 `5508406582f6`, `configs/u-boot.lock.json` |
| FPGA | MicroPhase v0.39 `system_top.bit`, loaded by U-Boot with `fpga loadb` (full load); FIT `config@1` |

Both builds produced the same image, and the release user flow rebuilt it from
a clean folder: `shasum -a 256 -c --ignore-missing SHA256SUMS` passed and
`e200-sd-assemble.py` wrote an image with the SHA256 above. The tests below ran
on the candidate image, so they apply to the draft byte for byte. The image was
written to the test microSD with matching readback.

## Setup

As in the [2026-12-04 record](validation-2026-12-04.md#setup): one E200, a macOS
client with native libiio 1.1.0 and legacy 0.26, the sticky RX overflow bit
cleared at 3 s and read before the end of the stream, and an RTL-SDR measuring
TX gaps. Every boot was logged on the UART, except the 1-hour run.

## Results

| Check | Result |
| --- | --- |
| Boot | SPL and U-Boot 2026.10; `fpga loadb` full load; in Linux `LVL_SHFTR_EN=0xF`, `FPGA_RST_CTRL=0` |
| `e200-selftest --rx-channels 1 --seconds 30` | PASS (twice) |
| Native RX 23 MS/s, NB=32, 600 s | 22.983 MS/s, no DMA overflow (twice) |
| Native RX 24 MS/s, NB=32, 600 s | 23.983 MS/s, no DMA overflow (twice) |
| Legacy 0.26 RX 23 MS/s, 600 s | 23.001 MS/s, no DMA overflow on two runs; one earlier run stopped, see below |
| Native TX 20 MS/s, NB=32, 600 s | 19.986–19.988 MS/s, 0 ms RF gaps (twice) |
| Legacy 0.26 TX 9.14 MS/s, 600 s | 9.152 MS/s, 0 ms RF gaps (twice) |
| Native RX 24 MS/s, NB=32, 3600 s | 23.997 MS/s, no DMA overflow between 3 s and 3595 s; uptime continuous; free memory unchanged |
| Warm reboots from Linux | 10 of 10: SPL banner, 512 MiB, login after 15 s, iiod running, 1 Gbit/s |
| Cold boots (power removed) | 5 of 5: full FPGA load, 512 MiB, login after 16 s, iiod running, 1 Gbit/s |
| dmesg | only the known xuartps, ci_hdrc and regulatory.db probe messages |

As before, the TX underflow bit reads 1 only at the last samples (580–590 s),
after the stream has ended.

**Unexplained restart.** In the first series the legacy RX run stopped after
about 30 s (`Unable to refill buffer: Broken pipe`, 16.75 MS/s after 1 s). By
the end of that series the SSH key, kept in RAM, was gone, so the board most
likely restarted then. The UART was not being logged at the time, and the U-Boot
watchdog is disabled. The legacy run passed on its own, then the whole series
passed again with the UART logged throughout, with no restart and continuous
uptime for 66 minutes. It has not happened since, including in the 1-hour run.

## Fixed during this validation

The first candidate let `bootm` load the FIT bitstream. U-Boot 2026.10 treats
our compressed bitstream as **partial**, so the PL is not cleared before
programming. After a warm reboot Linux hung twice, right after `ledtrig-cpu`,
and only a power cycle recovered the board. The released image loads the
bitstream with `fpga loadb`, which always does a full load. It booted 10 warm
reboots and 5 cold boots with no hang. See
[u-boot-bringup.md](u-boot-bringup.md#the-sd-u-boot-loads-the-bitstream-with-fpga-loadb).

## Not covered by this record

- **Cold boots:** 5 of the 10 planned in #58.
- **Two channels and simultaneous RX/TX**, as in the 2026-12-04 record.
- **QSPI boot:** the QSPI recipe still uses MicroPhase's U-Boot and was not
  tested.
- **Ethernet inside U-Boot** does not work (the GEM clock comes from the FPGA).
  It is not needed to boot from SD.

## Known limits

Unchanged from the [2026-12-04 record](validation-2026-12-04.md#known-limits).
Ethernet `rx_errors` was 12,863 after the second series, again with no visible
data loss.
