# FPGA experiments

These patches are applied after the vendor HDL patch in
`configs/fpga.lock.json`, but only when `E200_FPGA_EXPERIMENTAL=1`. The default
`fpga-build.sh` still reproduces the vendor v0.39 payload. The workflow exposes
the same switch as the `experimental` dispatch input. The resulting bitstream is
kept on the self-hosted runner and is not published.

## `0001-e200-rx2-fir.patch`

Issue #69: give RX2 the same decimate-by-8 FIR as RX1. The v0.39 design feeds
RX1 I/Q through `rx_fir_decimator` and wires RX2 I/Q directly into the packer,
whose write strobe is the RX1 FIR valid. RX2 is therefore subsampled without
anti-alias filtering and with a different group delay.

This experiment adds a second `util_fir_dec` instance for RX2, with the same
coefficients and decimation control, and feeds cpack channels 2/3 from it. It
keeps the existing RX1 valid as the packer write strobe; hardware validation
must confirm that both FIRs have identical latency and valid timing.

Expected output from `fpga-build.yml`: utilization and timing reports. The
bitstream stays on the runner under `~/fpga-builds/<run id>`.

## Result: run 48502650600 (2026-12-10)

Vivado 2023.2 on `heymman`, HDL `065c8f18`, same MicroPhase v0.39 base plus
this patch. Timing met.

| Resource | v0.39 baseline | RX2 FIR | Delta |
| --- | ---: | ---: | ---: |
| LUT | 12,710 | 13,333 | +623 (+4.9%) |
| Registers | 22,033 | 23,325 | +1,292 (+5.9%) |
| DSP | 72 | 94 | +22 (42.7% total) |
| BRAM tiles | 2 | 2 | 0 |
| WNS | +0.248 ns | +0.248 ns | unchanged |
| WHS | +0.026 ns | +0.010 ns | -0.016 ns, still positive |

The added FIR fits comfortably in the Zynq-7020 (126 DSP and ~39.9k LUT still
free). The critical path did not move: WNS is unchanged. The configuration
payload changed as expected (`4d455b03…` vs v0.39 `05f2b070…`).

This proves implementation feasibility, not functional correctness. Still
needed: simulation of valid/latency alignment, then a hardware test with the
bitstream (which stays on the runner for licensing reasons).

## Iteration 2: keep the raw channel enables

The first bitstream worked at full rate but produced zero samples in decimation
mode. The cpack channel enables must stay on the AD9361 `adc_enable_i1/q1`
signals, as in the vendor design. Only the data path goes through the second
FIR; RX1 FIR valid remains the common packer write strobe.

## Hardware validation (2026-12-10, E200)

Second iteration, run `48653625648`, bitstream SHA256 `5add6404…`. Booted on an
E200 with the dual-RX DTB (`adi,ad9363a`, 2R2T) and the 6.12.121 E200 kernel,
using the internal AD9361 TX->RX loopback and a DDS tone. `in_voltage_sampling_frequency`
selects bypass (30.72 MS/s) or decimation-by-8 (3.84 MS/s).

| Input | Rate | RX1 peak | RX2 peak | RX1/RX2 lag |
| --- | ---: | ---: | ---: | ---: |
| 5 MHz tone | 30.72 MS/s bypass | 121.5 dBFS | 121.5 dBFS | 0 |
| 5 MHz tone | 3.84 MS/s decimated | 51.5 dBFS | 51.5 dBFS | 0 |
| 100 kHz tone | 3.84 MS/s decimated | 114.5 dBFS | 114.5 dBFS | 0 |

The 5 MHz stopband tone is suppressed by about **70 dB** in decimation mode, and
RX1/RX2 match in amplitude and sample alignment. The first iteration (cpack
channel enables taken from the FIR outputs) produced zero samples in decimation
mode; keeping the raw AD9361 enables fixed it.

This validates the symmetric FIR data path, not RF sensitivity or ADS-B
reception. Those still need an antenna/signal generator and a host decoder.
