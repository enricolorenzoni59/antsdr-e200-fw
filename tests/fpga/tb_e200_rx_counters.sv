// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module tb_e200_rx_counters;
    reg adc_clk = 0, up_clk = 0, up_rstn = 1, adc_reset = 0;
    reg [1:0] rx_enabled = 0, rx_valid = 0;
    reg raw_valid = 0, raw_single_rx = 0;
    reg [47:0] raw_iq = 0;
    reg dma_write = 0, dma_active = 0, dma_ready = 0, dma_overflow = 0;
    reg up_wreq = 0, up_rreq = 0;
    reg [13:0] up_waddr = 0, up_raddr = 0;
    reg [31:0] up_wdata = 0;
    wire up_wack, up_rack;
    wire [31:0] up_rdata;

    localparam [13:0] ID = 14'hc00, SNAP = 14'hc01, SEQ = 14'hc02, C = 14'hc04;
    always #7 adc_clk = ~adc_clk;
    always #5 up_clk = ~up_clk;
    always @(posedge adc_clk)
        dma_overflow <= dma_write && !(dma_active && dma_ready);

    e200_rx_counters #(.COUNTER_WIDTH(3)) dut (
        .adc_clk, .adc_reset, .rx_enabled, .rx_valid, .raw_valid, .raw_single_rx,
        .raw_iq, .dma_write, .dma_active, .dma_overflow, .up_clk, .up_rstn,
        .up_wreq, .up_waddr, .up_wdata, .up_wack, .up_rreq, .up_raddr, .up_rdata, .up_rack
    );

    task automatic read_check(input [13:0] addr, input [31:0] value,
                              input bit expected_ack = 1);
        @(negedge up_clk);
        up_raddr = addr;
        up_rreq = 1;
        @(posedge up_clk);
        #1;
        if (up_rack !== expected_ack || up_rdata !== value)
            $fatal(1, "read %h: ack=%b value=%h expected ack=%b value=%h",
                   addr, up_rack, up_rdata, expected_ack, value);
        @(negedge up_clk);
        up_rreq = 0;
    endtask

    task automatic request_snapshot;
        @(negedge up_clk);
        up_waddr = SNAP;
        up_wdata = 1;
        up_wreq = 1;
        @(posedge up_clk);
        #1;
        if (!up_wack) $fatal(1, "snapshot write was not acknowledged");
        @(negedge up_clk);
        up_wreq = 0;
    endtask

    task automatic sample(input [1:0] enabled, input [1:0] valid,
                          input bit raw, input bit single_rx, input [47:0] iq,
                          input bit write_dma, input bit active, input bit ready);
        @(negedge adc_clk);
        rx_enabled = enabled;
        rx_valid = valid;
        raw_valid = raw;
        raw_single_rx = single_rx;
        raw_iq = iq;
        dma_write = write_dma;
        dma_active = active;
        dma_ready = ready;
    endtask

    initial begin
        #1 up_rstn = 0;
        #33 up_rstn = 1;
        repeat (5) @(negedge adc_clk);
        read_check(14'h0000, 0, 0);
        read_check(ID, 32'h45325201);
        sample(3, 3, 1, 0, {12'h800, 12'h7ff, 12'h001, 12'h800}, 1, 1, 1);
        sample(3, 1, 1, 1, {12'h800, 12'h7ff, 12'h7ff, 12'h002}, 1, 1, 0);
        sample(1, 3, 1, 0, {12'h7ff, 12'h800, 12'h002, 12'h003}, 1, 0, 0);
        sample(2, 3, 0, 0, 48'h800800800800, 1, 1, 1);
        sample(0, 0, 0, 0, 0, 0, 0, 0);
        request_snapshot();
        read_check(SNAP, 1);
        repeat (8) @(negedge up_clk);
        read_check(SNAP, 0);
        read_check(SEQ, 1);
        read_check(C+0, 3);
        read_check(C+1, 2);
        read_check(C+2, 1);
        read_check(C+3, 1);
        read_check(C+4, 1);
        read_check(C+5, 1);
        read_check(C+6, 2);
        read_check(C+7, 2);
        read_check(C+8, 1);

        // A snapshot stays put while counters advance and wrap (3-bit test ABI).
        sample(1, 1, 0, 0, 0, 0, 0, 0);
        repeat (5) @(negedge adc_clk);
        sample(0, 0, 0, 0, 0, 0, 0, 0);
        read_check(C, 3);

        // An ADC-side reset suspends measurement without losing the snapshot.
        @(negedge adc_clk) adc_reset = 1;
        request_snapshot();
        repeat (8) @(negedge up_clk);
        read_check(SEQ, 2);
        read_check(C, 1);
        read_check(C+6, 2);
        @(negedge adc_clk) adc_reset = 0;

        // A processor reset flushes both sides, even with a request in flight.
        request_snapshot();
        #1 up_rstn = 0;
        #37 up_rstn = 1;
        repeat (8) @(negedge up_clk);
        read_check(SEQ, 0);
        request_snapshot();
        repeat (8) @(negedge up_clk);
        read_check(SEQ, 1);
        for (int i = 0; i < 9; i++)
            read_check(C+i, 0);
        $display("RX_COUNTERS_SIM_PASS");
        $finish;
    end

    initial begin
        #10000;
        $fatal(1, "test timed out");
    end
endmodule
