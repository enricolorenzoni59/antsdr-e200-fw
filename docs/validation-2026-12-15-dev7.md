# E200 dev7 validation: own bitstream, boot-time 1R1T/2R2T, 10-minute soaks

Date: 2026-12-15. Image built from `release/dev7-own-fpga` on the self-hosted
runner (segment `package` on cached kernel/rootfs/iiod).

## Image

| Item | Value |
| --- | --- |
| SD image SHA256 | `678bf51ca1b7cf9469f344239e48c40978ba3f7bfa75d6df6d7af990f7193660` |
| FIT `e200.itb` SHA256 | `40d328d8f6abfff69cc41a9d6a97a3d27b55d69485f36c6e2c4bfd11af254915` |
| FPGA bitstream SHA256 | `576b685cad0d967e13a5fd5f25259a9a00d69881f4d1d6d77c3f4453abf8d491` (own project, RX2 FIR; payload `492b98d3…`) |
| Kernel | 6.12.120 + `0006-e200-drop-vcxo-node` |
| DTB single / dual | `80ce85c5…` / `f4f052d0…` |
| Profile | `iq24`, iiod 1.1.0, Buildroot 2026.11 |

The image was written without removing the SD from the board: the FIT was
downloaded into RAM (`/dev/mem` at `0x08000000`), U-Boot was interrupted on a
warm reboot and `fatwrite mmc 0:1 0x08000000 e200.itb 0x16cbab5` replaced the
FIT on the FAT partition. The board's Linux does not expose the SD controller
by design. `e200.cfg` was switched by the same `fatwrite` mechanism.

## Functional checks (internal TX->RX loopback, DDS tones)

1R1T (`e200.cfg=0`), `cf-ad9361-lpc` 2 channels:

| Input | RX rate | Peak | Level |
| --- | ---: | ---: | ---: |
| 5 MHz | 30.72 MS/s bypass | 5.0025 MHz | -26.6 dBFS |
| 5 MHz | 3.84 MS/s decimated | 1.53 MHz | -94.7 dBFS |
| 100 kHz | 3.84 MS/s decimated | 97.5 kHz | -31.8 dBFS |

2R2T (`e200.cfg=1`), `cf-ad9361-lpc` 4 channels:

| Input | RX rate | RX1 | RX2 | Lag |
| --- | ---: | ---: | ---: | ---: |
| 5 MHz | 30.72 MS/s bypass | -24.7 dBFS | -24.7 dBFS | 0 |
| 5 MHz | 3.84 MS/s decimated | -94.6 dBFS | -94.6 dBFS | 0 |
| 100 kHz | 3.84 MS/s decimated | -31.8 dBFS | -31.8 dBFS | 0 |

Driving only TX2 (DDS channels 2/3) produced RMS 1023.94 on RX2 and 0.0 on RX1,
confirming independent RX2 ADC/FIR/cpack paths.

The bitstream dated 2026/12/14 (2,481,820 bytes) was loaded by U-Boot; the
device tree no longer contains `mp5660`, and the `ad5660mp` IIO device is
absent. Network and iiod came up in both modes; `e200.cfg` missing falls back
to single RX.

## Soaks

| Mode | Duration | Channels | Rate | Average | Errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1R1T | 600 s | 2 | 24 MS/s | 23.63 MS/s | 0 |
| 2R2T | 600 s | 4 | 3.84 MS/s | 3.84 MS/s | 0 |

The 2R2T 24 MS/s case is not usable over 1 GbE (4 channels = ~246 MB/s); the
soak was run at 3.84 MS/s.

## Open items

- The official release-assets path still redacts/assembles the vendor v0.39
  bitstream; adapt it for the own bitstream before a public release.
- `e200-flash.py` is not yet in the release assets (PR #79 follow-up).
- The card used for this test is left with `e200.cfg=0` (single RX).
