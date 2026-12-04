# Hardware validation of main 39aa80e (2026-12-04)

## Image

| Item | Value |
| --- | --- |
| Commit | `39aa80ed` (`main`, after #51, #40, #43, #53, #44, #48, #45 and #38) |
| Build | `release-draft.yml`, GitHub-hosted runner, draft `v0.1.0-dev.3`; `candidate-build.yml` draft `candidate-main-final-47213247205` |
| `image.raw` SHA256 | `5815b7e0136233a61243ea29591c2ea48553b4abc4646743b4942e37925f94da` (identical in both builds and in the integration build) |
| Kernel | ADI `xlnx/release/v6.12.y-2026r1` `b486fe824008` (6.12.120), GCC 15 |
| libiio / iiod | upstream `main` 53e7a2a8 (1.1.0), with the E200 iiod patches |
| Ethernet PHY | RTL8211F bound by ID `001c.c916`, `phy-mode = "rgmii-id"` (#51) |

The image was written to the test microSD with matching readback. All checks
below ran on a single boot after a physical power cycle, with no software
reboot in between.

## Setup

- **Board:** one E200 (Z7020/AD9363).
- **Client:** a macOS host on gigabit Ethernet, running native libiio 1.1.0
  (53e7a2a8) and legacy libiio 0.26.
- **RX overflow check:** one persistent libiio context, opened before the
  stream, clears the sticky overflow bit (`cf-ad9361-lpc` 0x80000088, bit 2)
  at 3 s and reads it at 595 s while the stream is still running. Nothing else
  connects to the board during the run (see #52).
- **TX checks:** an RTL-SDR at 601 MHz, 2 MS/s, measures RF level gaps
  (< -6 dB) for the whole stream. The TX underflow bit is read every 10 s.

## Results

| Check | Result |
| --- | --- |
| Physical cold boot | PASS: automatic SD boot, expected kernel and iiod, PHY `0x001cc916`, 1000/full |
| `e200-selftest --rx-channels 1 --seconds 30` | PASS |
| Native RX 23 MS/s, NB=32, 600 s | 22.983 MS/s, no DMA overflow |
| Native RX 24 MS/s, NB=32, 600 s | 23.983 MS/s, no DMA overflow |
| Legacy 0.26 RX 23 MS/s, `-b 2097152`, 600 s | 23.001 MS/s, no DMA overflow |
| Native TX 20 MS/s, NB=32, 600 s | 19.987 MS/s, 0 underflow while streaming; 10 ms of RF gaps, all within the first 35 ms (stream start) |
| Legacy 0.26 TX 9.14 MS/s, 600 s | 9.152 MS/s, 0 underflow while streaming, 0 ms RF gaps |
| dmesg after all runs | no oops, BUG or warnings; only the known xuartps, ci_hdrc and regulatory.db probe messages |

The TX underflow bit reads 1 at the final sample (590 s) in both TX runs. That
read happens after the stream has ended, when the idle DMA always sets it.

## Not covered by this record

- **Two channels:** the image is qualified for single RX only.
- **Simultaneous RX and TX** streaming.
- **Recovery:** client kill/reconnect and SD rollback were not repeated on this
  image.

## Known limits

| Area | Behaviour |
| --- | --- |
| Native RX at 24 MS/s | At the board CPU limit (iiod about 80% of CPU). Opening new libiio contexts or SSH sessions during the first seconds can cause one overflow (#52). 23 MS/s leaves margin |
| New SSH session during RX | Can cause DMA overflow. Connect before capture |
| Kernel buffer count | `IIO_NB_BLOCKS`/`IIO_KBUFS` up to about 33 with 1 MiB blocks; 48 and above are rejected with -22 |
| Native RX block size | At most 1 MiB with `cached_rx=1` (the default) |
| Ethernet `rx_errors` | The counter grows during TX streams (13,598 after this session) with no visible data loss; also present before #53 |
| First TX block | The first milliseconds of a TX stream can be at low level (start latency, not a gap inside the stream) |
