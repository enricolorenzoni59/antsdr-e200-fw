# Qualification status

Developer preview. The current candidate runs Linux 6.12.122 (ADI base
`b486fe824008` + stable series, GCC 15), Buildroot 2026.11 (Arm GNU 15.2.rel1,
profile `iq24-bash`) and native libiio/iiod 1.1.0 (upstream `main` `019b292e`,
with the E200 iiod patches) for all firmware libraries, tools and iiod, without
the v0 ABI shim. It retains v0 network protocol support.

## main 2504f8f candidate, own FPGA bitstream, Linux 6.12.122 (2026-12-16)

`main` at `2504f8f` (PRs #80, #76 and #67) builds a candidate with own FPGA
bitstream, U-Boot SPL + U-Boot 2026.10 built from source, Linux 6.12.122,
Buildroot 2026.11 and libiio/iiod 1.1.0 (`019b292e`). Boot-time 1R1T/2R2T
selection uses FAT `/e200.cfg` (single RX default); `e200-flash.py` writes and
verifies the SD card. No MicroPhase HDL, boot binary or v0 ABI shim is used.

The Linux 6.12.122 image has SHA256
`4602d180fd385730b10fd165f1c13d1043256c3e689901c3ec32a41967c9daff` and was
tested by replacing only the FIT on the dev7 test card (identical `BOOT.bin`,
`u-boot.img`, `uEnv.txt` and `e200.cfg`). Verified:

- boot with kernel 6.12.122, AD9361/IIO devices, single-RX default and no
  oops/BUG/WARNING in dmesg;
- local self-test (22 checks);
- native RX at 24 MS/s for 120 s without overflow;
- native TX at 20 MS/s and legacy 0.26 TX at 9.14 MS/s for 60 s each without
  underflow while streaming;
- internal TX→RX loopback (DDS tones);
- 600 s 1R1T native RX at 24 MS/s with a single persistent libiio context:
  23.999 MS/s average, 0 errors, overflow register 0 at +3 s and +595 s;
- 2R2T 10-minute soak at 3.84 MS/s (4 channels, 0 errors);
- 600 s native TX at 20 MS/s: 19.986 MS/s effective, 0 underflow while
  streaming (the idle end-of-stream bit set at the final poll, as previously);
- 600 s legacy 0.26 TX at 9.14 MS/s: 9.151 MS/s effective, 0 underflow while
  streaming (same end-of-stream idle bit);
- three new SSH TCP connections during 30 s RX at 24 MS/s: no overflow; full
  authenticated SSH login unavailable from the test host;
- physical cold boot (2026-12-17): automatic boot, kernel 6.12.122,
  1000 Mb/s Ethernet, 4 IIO devices, 2 RX scan channels, iiod running, clean
  dmesg and all 22 self-test checks PASS;
- boot-time return to 2R2T (`e200.cfg=1`): 4 RX scan channels; dual-RX loopback
  matched RX1/RX2 at 5 MHz bypass and 97.5 kHz decimated, suppressed the 5 MHz
  tone in the decimated path, lag 0; restored to `e200.cfg=0` (2 channels) with
  network, iiod and clean dmesg verified.

The own-bitstream dev7 image (Linux 6.12.120, SHA256
`678bf51ca1b7cf9469f344239e48c40978ba3f7bfa75d6df6d7af990f7193660`) additionally
passed 10-minute soaks (1R1T 24 MS/s, 2R2T 3.84 MS/s, no errors), dual-RX
channel and path checks, and `e200.cfg` switching. See the
[dev7 validation record](validation-2026-12-15-dev7.md) and the
[6.12.122 validation record](validation-2026-12-16-kernel-6.12.122.md).

Still pending for the 6.12.122 candidate:

- TX RF-gap measurement with a receiver;
- full authenticated new-SSH-session RX overflow re-test.

The historical entries below are unchanged.

## main 957a4aa image, U-Boot 2026.10 (2026-12-07)

`main` at `957a4aa` builds the image with SHA256
`e7d52a9b01aede4441e2056d543deadf1a9faa3d7afae202d97f8bd33b48615e`, attached to
the release draft `v0.1.0-dev.6`. It boots with this project's U-Boot SPL and
U-Boot 2026.10; only the FPGA bitstream still comes from MicroPhase. The draft's
user flow rebuilt the same image from a clean folder.

On this image: self-test, the 10-minute RX and TX runs, 1 hour of native RX at
24 MS/s, 10 of 10 warm reboots and 5 of 5 cold boots passed. One legacy RX run
stopped after an unexplained restart that did not recur. See the
[validation record](validation-2026-12-07.md).

Still pending for publication: the FPGA bitstream source and redistribution
review ([#64](https://github.com/enricolorenzoni59/antsdr-e200-fw/issues/64)).

## main 39aa80e image (2026-12-04)

`main` at `39aa80ed` builds the image with SHA256
`5815b7e0136233a61243ea29591c2ea48553b4abc4646743b4942e37925f94da`. It is
attached to the release draft `v0.1.0-dev.3`. It was written to the test
microSD with matching readback.

After a physical power cycle, on a single boot, these checks passed:

- automatic SD boot with the expected kernel, iiod and gigabit PHY;
- the local self-test;
- native RX at 23 and 24 MS/s and legacy RX at 23 MS/s, 10 minutes each,
  with no DMA overflow;
- native TX at 20 MS/s and legacy TX at 9.14 MS/s, 10 minutes each, with no
  underflow or RF gaps after the stream start.

Still pending for publication: runtime notices and vendor BOOT.BIN/FSBL/FPGA
source and redistribution review. See the
[validation record](validation-2026-12-04.md).

## Linux 6.12.120 / libiio 1.1.0 image (2026-12-02)

`main` at `2a380640` was built and written to the test microSD with matching
readback. Image SHA256:
`09cc3c8acc00e46343e8cae2c191f2ff42ecec90e292538529ccb014439f9375`.
It booted automatically after a software reboot.

Checks that passed:

- TX: single-frame and last-block delivery (#29), with all three clients.
- Legacy TX streams at 9.14 and 15 MS/s, with no underflow or RF gaps, while
  native clients connect (#30).
- Native TX at 20 MS/s.
- Native RX at 24 MS/s for 120 s, with no overflow, with libiio 1.1.0 and
  1.0.0 clients.
- The local self-test.

Still pending for this image:

- physical cold boot;
- 10-minute runs;
- a re-test of the new-SSH RX overflow.

See the [validation record](validation-2026-12-02.md).

## Native-IIO image (2026-10-27)

Commit `8c9e7901c2587b5933db4ad55ce50bc5399402ef` completed a fresh ARM build
and was installed with verified SD readback. Image SHA256:
`4c6ec10df862d81f802bcaf9b79f4347a7f7e525c52576adc5808c72dfabf5de`.

Automatic warm boot, all 22 local self-tests, the ARM libad9361 read test,
10-minute 24 MS/s single-RX captures with each client, and pause/kill/reconnection
recovery passed. A new SSH connection during RX still caused DMA overflow;
commands over an existing connection passed a ten-minute test with 19 light
diagnostics at 23.998402 MS/s and no detected DMA overflow after startup.
Physical cold boot remains pending for this image. See the
[complete native-image record](native-iio-validation-2026-10-27.md) for scope,
measurements and remaining checks.

## SSH stress investigation (2026-10-27)

Nice, CPU affinity, `SCHED_IDLE` and iiod realtime trials did not reliably avoid
fresh-SSH overflow. A separately built 4 MiB DMA candidate lost baseline
throughput and was rejected. Both candidates were reverted; the restored image
and measurements are recorded in the [investigation report](ssh-rx-investigation-2026-10-27.md).

Subsequent [connection-phase tests](ssh-handshake-validation-2026-10-27.md)
reproduced overflow before password submission and before disconnect. Public-key
authentication, Curve25519 and an optimized Dropbear build did not fix it.
A ten-minute 22 MS/s test failed at 460.823 s despite a 60-second pass.
The firmware was unchanged throughout these tests.

## Historical mixed-runtime image

The checks below apply to the exact pre-migration image identified here. They
do not qualify the new libad9361 build, local tools or consolidated runtime.

| Check | Status |
| --- | --- |
| Kernel, rootfs, patched iiod and SD packaging | PASS on commit `f3e6be04aa72dfee4fc1de5f5bd7553bd7767760` |
| Default `./build.sh` from a new clone | PASS in 6,631.222 seconds (1 h 50 min 31 s); fresh project outputs, cached Docker image layers |
| Host tests | Image integrity guards, board self-test, transport sanitizers, 104 RX layout checks and pipeline tests in CI |
| microSD write/readback | PASS: all 129 MiB written and read back with matching SHA256; previous contents of that region backed up |
| Automatic warm boot | PASS with the packaged vendor BOOT.BIN; Linux, iiod, SSH and 1 Gbit/s full-duplex Ethernet checked |
| Firmware rollback and reinstall | PASS: previous SD contents restored with matching readback, Linux 6.12.77 booted and legacy RX at 4 MS/s passed for 30 s; candidate reinstalled with matching readback and automatic warm boot |
| Cold boot | PASS: operator-confirmed physical power cycle, automatic SD boot, expected kernel/iiod, gigabit Ethernet and 60-second 24 MS/s checks with both clients |
| Single RX at 24 MS/s, native 1.0 and legacy 0.26 | PASS: 10 minutes per client on the exact image below |
| Client failure recovery and initial final reconnections | PASS for native and legacy clients |
| Post-reinstall native RX without SSH | PASS: 600.004 s at 23.998683 MS/s, no detected DMA overflow |
| Post-reinstall legacy reconnection without SSH | PASS: 60.046 s at 23.994057 MS/s, no detected DMA overflow |
| New SSH sessions during native RX | FAIL: overflow reproduced; increasing iiod priority did not prevent it |
| SSH connected before native RX | PASS: 600.002 s at 23.998782 MS/s with 19 timed diagnostic commands over the existing connection, no detected DMA overflow |
| Independent clean-build reproducibility | PASS: two clean project builds of the tested commit produced identical images using the same Docker builder images on the same VM; second build took 6,572.128 s (1 h 49 min 32 s) |
| Software source collection | PASS: 246 inventory files, all SHA256 values verified for the tested build; runtime/vendor license review pending |
| Firmware inventory and software notices | Firmware-wide review SPDX validated: 757 files, 35 component groups; 14 target source archives, separate Arm corresponding sources and 33 notice texts checked. Vendor redistribution review remains open |
| Image privacy and SSH provisioning | Known-identifier scan passed for the SD image, uncompressed kernel and 1,196 unpacked rootfs entries; no embedded authorized SSH keys or host-key files found. Password-only SSH login with the documented development credentials passed |

## Tested image (2026-09-28)

`build/image.raw`: 135,266,304 bytes (129 MiB), SHA256
`61ce58f1ed89a4d3a1de54080c922821d14c5aafb909afe5186feb4df9e9542b`.
Both clean builds of `f3e6be04aa72dfee4fc1de5f5bd7553bd7767760` produced this hash,
which also matches the earlier staged build. They took 6,631.222 s and
6,572.128 s on the same Linux x86-64 VM with four vCPUs, approximately 8 GiB RAM
and two build jobs. The second build used a new clone and fresh project outputs;
the three Docker builder image identities matched. Rebuilding the builders from
scratch or reproducing on another host has not been tested. Later repository
changes recorded here affect documentation only, not the tested build inputs.

The existing firmware was booted temporarily with SD0 enabled in a RAM-only
device tree. The unmounted test card was identified, backed up over the affected
range, written and read back. An unattended software reboot then loaded the
new image from SD. No saved bootloader environment or QSPI writes were made.
The released-image candidate still disables Linux access to the storage controllers.

The rollback test restored the previous contents of the entire written region,
verified its readback hash, and booted the previous Linux 6.12.77 firmware. Legacy
RX ran at 3.998487 MS/s for 30.027 s without detected DMA overflow. The candidate
was then reinstalled, read back with the hash above, and booted automatically.
Linux 6.12.111, the expected iiod hash, two CPUs, gigabit Ethernet and the normal
storage-disabled profile were checked. This establishes software rollback on
the identified test card, not recovery from a card that cannot boot at all.

After an operator-confirmed physical power cycle, passive UART capture recorded
automatic SD/FIT boot with the expected kernel hash, iiod startup and gigabit
Ethernet. Console checks confirmed the daemon hash and an empty `/root/.ssh`.
Post-cold-boot single-RX checks passed: native 60.001 s at 23.990188 MS/s and
legacy 60.049 s at 23.992743 MS/s, with no detected DMA overflow after the
one-second startup exclusion. Power-off duration was not independently measured.

| Client | Request size | Duration | Measured complex MS/s | DMA overflow after startup |
| --- | --- | --- | --- | --- |
| libiio 1.0 native | 262,144 samples / 1 MiB | 600.001 s | 23.997949 | None detected |
| libiio 0.26 legacy | 2,097,152 samples / 8 MiB | 600.072 s | 23.999011 | None detected |

Both tests used one RX, I16/Q16 and 32 kernel buffers. The first startup second
was excluded from overflow assessment. Initial 60-second checks, recovery from
paused/killed clients and final 60-second reconnections passed for both clients.
These checks measure transport throughput and the DMA overflow indicator; they
do not establish RF sensitivity or sample-by-sample continuity. Four-hour tests
were cancelled in favor of the requested ten-minute scope and are not claimed.

After reinstalling the same image, a 60-second native check detected overflow at
38.21 s while an SSH diagnostic session was active. A subsequent 600-second run
without SSH passed. A controlled 90-second run then reproduced overflow after
the first deliberately scheduled SSH diagnostic session, around 30 s into RX.
The SSH command read kernel/daemon identity, Ethernet state, CPU state and the
storage profile. Repeating the new-connection test with iiod nice priority -10
still produced overflow; the original priority was restored afterward.

With SSH authenticated before RX, the same commands passed first a 90-second
check and then a 600-second check with 19 invocations at 30-second intervals.
The latter explicitly prevented fallback to a new SSH connection. Both used
the original iiod priority. The temporary SSH connection was closed afterward;
no persistent firmware or cryptographic configuration was changed. These
observations implicate new-session setup, but do not isolate its internal cause
or qualify arbitrary concurrent workloads. Complete SSH login before capture.
The failed checks remain part of the qualification record.

Results cover one E200; its physical PCB revision has not been recorded.
TX, dual RX and QSPI programming remain outside the initial release scope.
Raw laboratory logs and device identifiers are kept outside the repository.
