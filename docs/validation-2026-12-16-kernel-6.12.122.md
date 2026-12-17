# Hardware validation of Linux 6.12.122 candidate (2026-12-16)

## Image

| Item | Value |
| --- | --- |
| Source | `main` at `2504f8f` (code identical to the `241112e` build; later commits docs only) |
| Build | self-hosted E200 runner, `kernel` and `package` stages |
| SD image SHA256 | `4602d180fd385730b10fd165f1c13d1043256c3e689901c3ec32a41967c9daff` |
| FIT `e200.itb` SHA256 | `585c85cbf9f7ec33fa7f8615e783f79a7a85d90c36a23578d6c1e642ee1bcf23` (23,907,029 bytes) |
| Kernel | ADI `xlnx/release/v6.12.y-2026r1` `b486fe824008` + stable 6.12.122, GCC 15 |
| Device trees single / dual | `80ce85c5…` / `f4f052d0…` |
| FPGA bitstream | `576b685c…` (own `projects/e200` on ADI HDL, unchanged from dev7) |
| Userspace | Buildroot 2026.11, Arm GNU 15.2.rel1, native libiio 1.1.0 (019b292e) + iiod patches |

The dev7 test card was updated without removing the microSD: the new FIT was
fetched over HTTP into board RAM at `0x08000000` through `/dev/mem`, U-Boot was
interrupted on a warm reboot and `fatwrite mmc 0:1 0x08000000 e200.itb 0x16ccad5`
replaced the FIT on the FAT partition. The rebuilt image's `BOOT.bin`,
`u-boot.img`, `uEnv.txt` and `e200.cfg` remain identical to the card's files, so
only the FIT (kernel, rootfs and FPGA payload) changed.

## Results

| Check | Result |
| --- | --- |
| Boot | `6.12.122-gb486fe824008-dirty`; AD9361 and IIO devices present; RX scan channels = 2 (single RX default); Ethernet up; no oops/BUG/WARNING in dmesg |
| `e200-selftest --rx-channels 1 --seconds 30` | PASS, all 22 checks |
| Native RX 24 MS/s, NB=32, 120 s | 23.916 MS/s average, DMA overflow register 0 at every 10 s poll |
| Native RX 24 MS/s, NB=32, 600 s, single persistent context | 23.999 MS/s average, 0 errors; overflow register 0 at +3 s clear and +595 s read from the same context (no extra polling contexts) |
| Native RX 24 MS/s, NB=32, 600 s, separate polling contexts | 23.983 MS/s average, exit 0; overflow register 0 at every poll through 580 s, sticky `0x4` at the final 590 s poll (repeated polling contexts; 24 MS/s is the documented CPU limit, see #52) |
| Native RX 23 MS/s, NB=32, 600 s, separate polling contexts | 22.983 MS/s average, exit 0; overflow register 0 at every poll through 580 s, sticky `0x4` at the final 590 s poll (periodic polling contexts) |
| Native TX 20 MS/s, NB=32, 60 s | exit 0, 19.873 MS/s effective, TX underflow register 0 at every poll from +10 s (cleared at +3 s) |
| Legacy 0.26 TX 9.14 MS/s, KBUFS=32, 60 s | exit 0, 9.241 MS/s effective, TX underflow register 0 at every poll |
| Native TX 20 MS/s, NB=32, 600 s | exit 0, 19.986 MS/s effective, TX underflow register 0 at every poll through 580 s, `0x1` at the final 590 s poll (end-of-stream/idle behavior as in earlier records) |
| Legacy 0.26 TX 9.14 MS/s, KBUFS=32, 600 s | exit 0, 9.151 MS/s effective, TX underflow register 0 at every poll through 580 s, `0x1` at the final 590 s poll (end-of-stream/idle behavior) |
| New SSH connections during RX | Three new TCP connections to board sshd port 22 (banner exchange) during a 30 s persistent-context 24 MS/s RX capture: no overflow (0x0 at +3 s clear and +25 s read), 23.974 MS/s; full authenticated board SSH login from the test host still hangs and was not re-tested |
| Internal TX→RX loopback (DDS tones, 1000 MHz TX/RX LO) | 5 MHz bypass peak 5.0025 MHz; 5 MHz tone rejected in 3.84 MS/s decimated path; 100 kHz tone received at 97.5 kHz in 3.84 MS/s decimated path |
| Switch to 2R2T via `e200.cfg=1` | U-Boot `fatwrite` + reboot; kernel `6.12.122-gb486fe824008-dirty`; RX scan channels = 4 |
| Dual-RX loopback, 5 MHz tone, bypass 30.72 MS/s | RX1 and RX2 peak 5.0025 MHz; RX1 -12.27 dBFS, RX2 -11.98 dBFS; lag 0 samples, correlation 0.998754 |
| Dual-RX loopback, 5 MHz tone, decimated 3.84 MS/s | Suppressed on both: RX1 strongest noise -79.40 dBFS, RX2 -70.24 dBFS; no coherent 5 MHz tone |
| Dual-RX loopback, 100 kHz tone, decimated 3.84 MS/s | RX1 and RX2 peak 97.5 kHz; RX1 -17.98 dBFS, RX2 -18.57 dBFS; lag 0 samples, correlation 0.999778 |
| 2R2T soak, 4 channels, 3.84 MS/s, 600 s | 2,303,983,616 samples, 3.84 MS/s average, 0 errors |
| Restore `e200.cfg=0` | Reboot to single RX; 2 RX scan channels; kernel 6.12.122; ping 3/3, `iio_info` connected with 4 IIO devices; dmesg no oops/BUG/WARNING |
| Physical cold boot (2026-12-17) | Passed: automatic boot after a power cycle; checked after ~20 s uptime: kernel `6.12.122-gb486fe824008-dirty`, Ethernet carrier 1 at 1000 Mb/s, 4 IIO devices, 2 RX scan channels, `iiod` running, dmesg with no oops/BUG/WARNING; `e200-selftest --rx-channels 1 --seconds 30` PASS all 22 checks |
| dmesg after all runs | no oops, BUG or WARNING |

TX streams were fed with a continuous waveform through native libiio 1.1.0
(`iio_rwdev`) and legacy libiio 0.26 (`iio_writedev`) with the TX underflow bit
polled every 10 s. The internal TX→RX loopback exercised the RF/DAC/ADC paths
with DDS tones after the stream tests.

## Not covered by this record

- RF-receiver measurement of TX output gaps (no RTL-SDR was attached during
  this session).
- A full authenticated new-SSH-session RX overflow re-test (new TCP SSH connections only were checked above).
- RF receiver level/clipping checks and RF-gap measurement.
