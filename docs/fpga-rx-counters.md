# E200 FPGA RX counters

The experimental profile adds read-only taps to the AD936x RX path and the
AXI DMAC FIFO input. It exposes a snapshot through the existing ADC core's
debug registers on `cf-ad9361-lpc`. The IIO scan elements and data path keep
their normal layout. See [#68](https://github.com/enricolorenzoni59/antsdr-e200-fw/issues/68).

## Build and read a snapshot

Use the `rx-counters` profile in the FPGA workflow or run on Heymman:

```sh
E200_FPGA_PROFILE=rx-counters scripts/fpga/fpga-build.sh "$HOME/fpga-builds/rx-counters"
```

Use a fresh output directory for each build. The default `v039` profile
continues to reproduce the MicroPhase payload. The counter profile adds logic
and reports a different payload. Keep the experimental bitstream private
while the [vendor HDL license review](licensing.md) is pending.

After booting the experimental bitstream on a test card, build the host
reader with a native libiio 1.x development installation:

```sh
cc -std=c11 -O2 -Wall -Wextra scripts/fpga/e200-rx-counters.c \
  $(pkg-config --cflags --libs libiio) -o e200-rx-counters
./e200-rx-counters ip:192.168.1.10 5
```

The optional interval is in seconds. Omitting it reads one snapshot. The
reader uses one persistent IIO context, so start it before starting the RX
capture. Use a single snapshot writer while collecting data. The program
reports a sequence change during a read as an error.

## Register map

Offsets below are byte offsets from the ADC core base. With `iio_reg` or the
libiio register API, set bit 31 to address the FPGA registers.

| Offset | Access | Meaning |
| --- | --- | --- |
| `0x3000` | R | ABI identifier `0x45325201` |
| `0x3004` | R/W | Write 1 to request a snapshot. Bit 0 reads busy until the snapshot is ready. Writes while busy are ignored. |
| `0x3008` | R | Snapshot sequence, incremented on completion |
| `0x3010`, `0x3014` | R | RX1 and RX2 valid complex samples, respectively, after TDD validity gating and before the receive FIR and packer. Both I/Q lanes must be enabled and valid. |
| `0x3018`–`0x3024` | R | RX1 I, RX1 Q, RX2 I and RX2 Q rail hits, in that order. A hit is a raw signed 12-bit word of −2048 or +2047 before format, DC and I/Q correction. Counts follow the scan enable and exclude RX2 in single-receiver interface mode. They can include raw samples outside TDD windows. |
| `0x3028` | R | Accepted 64-bit beats at the DMAC FIFO ingress |
| `0x302c` | R | Rejected beats, including attempts outside an active DMA transfer |
| `0x3030` | R | Rejected beats while the DMAC transfer-active signal was asserted |

The ADC, packer and FIFO input share a sample clock. The FIFO receiver
registers its rejection flag one clock after an attempted write. The monitor
pairs that flag with the corresponding delayed write strobe and active flag.
FIFO acceptance does not imply a completed DDR write or delivery to the host.

One accepted beat holds two complex samples in single RX, or one sample
from each receiver in dual RX, with a stable I/Q scan mask. The pre-FIR
counts and DMA beat counts cover different points in the stream. Allow for
decimation, packer state and in-flight samples when comparing snapshots.
Capture the start and end of an interval under the same scan configuration.
An ADC reset suspends counting. A processor fabric reset or FPGA reload
clears the counters and the sequence. All counters wrap modulo 2³².

Snapshot data is held in the sample domain until a subsequent request. The
request and acknowledgement cross through separate two-flop synchronizers.
An explicit maximum datapath delay constrains the held data going into the
processor snapshot registers. Use the sequence register before and after
reading the words to detect a second writer. A stopped sample clock prevents
a new snapshot from completing.

## Verify

Run the module test with Icarus Verilog:

```sh
iverilog -g2012 -s tb_e200_rx_counters -o /tmp/e200-rx-sim \
  board/antsdr-e200/fpga/e200_rx_counters.v tests/fpga/tb_e200_rx_counters.sv
vvp /tmp/e200-rx-sim
```

On the test card, compare 10-minute single-RX and dual-RX runs against the
v0.39 firmware at the same configuration and block sizes. Record host
sample counts, the existing DMA overflow status, and snapshot deltas.
Use a separate capture with controlled receiver backpressure to check
that active-transfer rejections increase. Check timing, CDC and utilization
against v0.39, including the baseline's unconstrained VCXO paths.
