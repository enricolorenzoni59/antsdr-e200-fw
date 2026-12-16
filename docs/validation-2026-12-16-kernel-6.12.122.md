# Hardware validation of Linux 6.12.122 candidate (2026-12-16)

## Image

| Item | Value |
| --- | --- |
| Source branch | `bump/linux-stable` merged with `main` (`fcd9056`) |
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
| Native TX 20 MS/s, NB=32, 60 s | exit 0, 19.873 MS/s effective, TX underflow register 0 at every poll from +10 s (cleared at +3 s) |
| Legacy 0.26 TX 9.14 MS/s, KBUFS=32, 60 s | exit 0, 9.241 MS/s effective, TX underflow register 0 at every poll |
| Internal TX→RX loopback (DDS tones, 1000 MHz TX/RX LO) | 5 MHz bypass peak 5.0025 MHz; 5 MHz tone rejected in 3.84 MS/s decimated path; 100 kHz tone received at 97.5 kHz in 3.84 MS/s decimated path |
| dmesg after all runs | no oops, BUG or WARNING |

TX streams were fed with a continuous waveform through native libiio 1.1.0
(`iio_rwdev`) and legacy libiio 0.26 (`iio_writedev`) with the TX underflow bit
polled every 10 s. The internal TX→RX loopback exercised the RF/DAC/ADC paths
with DDS tones after the stream tests.

## Not covered by this record

- RF-receiver measurement of TX output gaps (no RTL-SDR was attached during
  this session).
- Physical cold boot, 10-minute runs and new-SSH-session RX overflow (these
  remain pending as in the earlier validation records).
- Dual-RX boot/stream re-validation on this kernel build (device tree included
  and built; 1R1T was tested).
