# Hardware validation of main 2a38064 (2026-12-02)

## Image

| Item | Value |
| --- | --- |
| Commit | `2a380640` (`main`, merge of #33) |
| Build | `candidate-build.yml`, GitHub-hosted runner, draft `candidate-main-final-46872457156` |
| `image.raw` SHA256 | `09cc3c8acc00e46343e8cae2c191f2ff42ecec90e292538529ccb014439f9375` |
| Kernel | ADI 6.12.120, GCC 15, with the TX drain patch (`tx_drain_timeout_ms=2000`) |
| Userspace | Buildroot 2026.08.2, Arm GNU 15.2.rel1 |
| libiio / iiod | upstream `main` e6064c81 (1.1.0), with the E200 iiod patches 0001–0011 |

The image was written to the test microSD with matching readback. The board booted it automatically after a software reboot. Both the board tools and the server report libiio 1.1.0 with git tag e6064c81.

## Setup

- **Board:** one E200.
- **Clients:** a macOS host on gigabit Ethernet, running:
  - native libiio 1.1.0 (e6064c81);
  - native libiio 1.0.0;
  - legacy libiio 0.26.
- **TX checks:** an RTL-SDR behind a 30 dB attenuator at 1090 MHz, 4 MS/s, with an ADS-B decoder.
- **Decode efficiency:** about 40% of frames decode even when all are transmitted. Counts below are relative to that.

## Results

| Check | Result |
| --- | --- |
| ADS-B single frame per session (1 block), 30 sessions | board `iio_rwdev` 10/30, native 1.1.0 15/30, legacy 0.26 11/30. All sessions completed. Before #29, the native client sent nothing (0/30) |
| Last blocks of a 10-block burst (indices 90–99), 15 sessions | decoded as often as indices 0–4, for all three clients. Before #29 they were never transmitted |
| TX drain A/B (mmap client disabling immediately) | drain 2000 ms: 215 frames over 96 indices. Drain 0: 11 frames, index 0 only. Disable takes 111.7 ms vs 0.6 ms |
| Native TX 20 MS/s, 60 s | 0 underflow |
| Legacy TX DVB-T2-like 9.14 MS/s, 60 s, with a native client polling registers every 10 s | 0 underflow, 0 ms RF gaps (#30 fixed) |
| Legacy TX 15 MS/s, 60 s | 0 underflow, 0 ms RF gaps |
| Native RX 24 MS/s, NB=32, 120 s, client 1.1.0 | 23.9 MS/s, no DMA overflow |
| Native RX 24 MS/s, client 1.0.0 against server 1.1.0 | no DMA overflow (compatible) |
| `e200-selftest --rx-channels 1` | PASS |
| dmesg | no oops, BUG or warnings |

## Not covered by this record

- **Cold boot:** a physical power cycle of this exact image.
- **Long runs:** 10-minute tests. Runs here were 60–120 s.
- **SSH:** the new-SSH-session RX overflow was not re-tested.
- **Recovery:** client recovery and rollback.

## Known limits

| Area | Behaviour |
| --- | --- |
| Legacy TX above about 18 MS/s | The 0.26 client does not sustain 20 MS/s; native clients do |
| Legacy RX at 24 MS/s from macOS | 22.8–23.4 MS/s with overflow; native clients sustain it |
| End of an RX capture with NB=32 | The last data arrives about 0.4 s late. This is client queue depth (32 × 262,144 samples), and it is absent with NB=4. No data is lost |
| First TX block after an idle connection | Can take up to 0.5 s to start. This is start latency, not a gap inside a stream |
| Data-format change during a legacy stream | Not reachable on E200: scan formats are fixed at driver probe (#34) |
