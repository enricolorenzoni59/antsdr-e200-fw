# FPGA experiments

These patches are applied after the vendor HDL patch in
`configs/fpga.lock.json`. They are experimental: the resulting bitstream is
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
