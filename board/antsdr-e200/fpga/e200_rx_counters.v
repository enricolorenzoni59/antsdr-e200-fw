// SPDX-License-Identifier: MIT
`timescale 1ns/1ps

// The ADC output, packer and DMAC FIFO input all use adc_clk on the E200.
// Only the held snapshot crosses into the processor clock domain.
module e200_rx_counters #(
    parameter COUNTER_WIDTH = 32
) (
    input wire adc_clk,
    input wire adc_reset,
    input wire [1:0] rx_enabled,
    input wire [1:0] rx_valid,
    input wire raw_valid,
    input wire raw_single_rx,
    input wire [47:0] raw_iq,
    input wire dma_write,
    input wire dma_active,
    input wire dma_overflow,

    input wire up_clk,
    input wire up_rstn,
    input wire up_wreq,
    input wire [13:0] up_waddr,
    input wire [31:0] up_wdata,
    output reg up_wack,
    input wire up_rreq,
    input wire [13:0] up_raddr,
    output reg [31:0] up_rdata,
    output reg up_rack
);
    localparam COUNTERS = 9;
    localparam BANK = 9'h060; // Byte offsets 0x3000 through 0x307c.
    localparam SNAPSHOT = 5'd1;
    localparam FIRST_COUNTER = 5'd4;

    reg [COUNTER_WIDTH-1:0] counters [0:COUNTERS-1];
    reg dma_write_d, dma_active_d;
    wire [COUNTERS-1:0] increment;
    wire [1:0] raw_pair_valid = rx_enabled & {~raw_single_rx, 1'b1} & {2{raw_valid}};

    function rail_hit;
        input [11:0] sample;
        begin
            rail_hit = (sample == 12'h800) || (sample == 12'h7ff);
        end
    endfunction

    assign increment[0] = rx_enabled[0] && rx_valid[0];
    assign increment[1] = rx_enabled[1] && rx_valid[1];
    assign increment[2] = raw_pair_valid[0] && rail_hit(raw_iq[11:0]);
    assign increment[3] = raw_pair_valid[0] && rail_hit(raw_iq[23:12]);
    assign increment[4] = raw_pair_valid[1] && rail_hit(raw_iq[35:24]);
    assign increment[5] = raw_pair_valid[1] && rail_hit(raw_iq[47:36]);
    // ADI src_fifo_inf registers rejection one clock after the write.
    // Count all rejects and the subset during an active DMA transfer.
    assign increment[6] = dma_write_d && !dma_overflow;
    assign increment[7] = dma_write_d && dma_overflow;
    assign increment[8] = dma_write_d && dma_overflow && dma_active_d;

    (* ASYNC_REG = "TRUE" *) reg [1:0] adc_reset_sync;
    always @(posedge adc_clk or negedge up_rstn) begin
        if (!up_rstn)
            adc_reset_sync <= 0;
        else
            adc_reset_sync <= {adc_reset_sync[0], 1'b1};
    end
    wire adc_monitor_resetn = adc_reset_sync[1];

    reg cpu_request;
    reg adc_ack;
    (* ASYNC_REG = "TRUE" *) reg [1:0] adc_request_sync;
    (* ASYNC_REG = "TRUE" *) reg [1:0] cpu_ack_sync;
    reg [COUNTERS*COUNTER_WIDTH-1:0] adc_hold;
    reg [COUNTERS*COUNTER_WIDTH-1:0] cpu_snapshot;
    reg cpu_seen, snapshot_valid;
    reg [31:0] sequence_id;
    wire busy = cpu_request != cpu_seen;
    wire write_selected = up_wreq && up_waddr[13:5] == BANK;
    wire read_selected = up_rreq && up_raddr[13:5] == BANK;
    wire [4:0] read_word = up_raddr[4:0];

    integer index;
    always @(posedge adc_clk or negedge adc_monitor_resetn) begin
        if (!adc_monitor_resetn) begin
            dma_write_d <= 0;
            dma_active_d <= 0;
            adc_request_sync <= 0;
            adc_ack <= 0;
            for (index = 0; index < COUNTERS; index = index + 1)
                counters[index] <= 0;
        end else begin
            adc_request_sync <= {adc_request_sync[0], cpu_request};
            dma_write_d <= dma_write && !adc_reset;
            dma_active_d <= dma_active;
            if (!adc_reset)
                for (index = 0; index < COUNTERS; index = index + 1)
                    if (increment[index])
                        counters[index] <= counters[index] + 1'b1;
            if (adc_request_sync[1] != adc_ack)
                adc_ack <= adc_request_sync[1];
        end
    end

    // Validity is reset with the handshake. The payload registers can retain
    // their bits across reset without adding hundreds of loads to reset nets.
    integer hold_index;
    always @(posedge adc_clk)
        if (adc_monitor_resetn && adc_request_sync[1] != adc_ack)
            for (hold_index = 0; hold_index < COUNTERS; hold_index = hold_index + 1)
                adc_hold[hold_index*COUNTER_WIDTH +: COUNTER_WIDTH] <= counters[hold_index];

    always @(posedge up_clk)
        if (up_rstn && cpu_ack_sync[1] != cpu_seen)
            cpu_snapshot <= adc_hold;

    always @(posedge up_clk) begin
        if (!up_rstn) begin
            cpu_request <= 0;
            cpu_ack_sync <= 0;
            cpu_seen <= 0;
            snapshot_valid <= 0;
            sequence_id <= 0;
            up_wack <= 0;
            up_rdata <= 0;
            up_rack <= 0;
        end else begin
            cpu_ack_sync <= {cpu_ack_sync[0], adc_ack};
            if (write_selected && up_waddr[4:0] == SNAPSHOT && up_wdata == 32'd1 && !busy)
                cpu_request <= ~cpu_request;
            if (cpu_ack_sync[1] != cpu_seen) begin
                cpu_seen <= cpu_ack_sync[1];
                snapshot_valid <= 1;
                sequence_id <= sequence_id + 1'b1;
            end

            up_wack <= write_selected;
            up_rack <= read_selected;
            up_rdata <= 0;
            if (read_selected) begin
                case (read_word)
                    5'd0: up_rdata <= 32'h45325201; // E2R, ABI 1.
                    SNAPSHOT: up_rdata <= {31'd0, busy};
                    5'd2: up_rdata <= sequence_id;
                    default:
                        if (snapshot_valid && read_word >= FIRST_COUNTER && read_word < FIRST_COUNTER + COUNTERS)
                            up_rdata <= cpu_snapshot[(read_word-FIRST_COUNTER)*COUNTER_WIDTH +: COUNTER_WIDTH];
                endcase
            end
        end
    end
endmodule
