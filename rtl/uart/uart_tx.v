`timescale 1ns/1ps
// ============================================================================
// uart_tx.v — Phát 1 byte UART 8N1: khung 10 bit = start(0), 8 data (LSB trước), stop(1)
//   Mỗi bit giữ CLK_HZ/BAUD = 434 chu kỳ (50 MHz, 115200 baud).
//   busy = 1 từ chu kỳ sau start đến hết stop bit.
// ============================================================================
module uart_tx #(
    parameter CLK_HZ = 50_000_000,
    parameter BAUD   = 115_200
)(
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] data,
    input  wire       start,        // xung 1 chu kỳ, chỉ nhận khi busy = 0
    output reg        tx,           // chân TX ra ngoài (rảnh = 1)
    output reg        busy
);
    localparam integer BIT_CLKS = CLK_HZ / BAUD;               // = 434

    reg [$clog2(BIT_CLKS)-1:0] ccnt;
    reg [3:0]                  bitn;     // 0..9
    reg [9:0]                  sh;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx <= 1'b1; busy <= 1'b0; ccnt <= 0; bitn <= 0; sh <= 10'h3FF;
        end else if (!busy) begin
            tx <= 1'b1;
            if (start) begin
                sh   <= {1'b1, data, 1'b0};      // stop | data | start
                busy <= 1'b1; ccnt <= 0; bitn <= 0;
                tx   <= 1'b0;                    // start bit ra ngay
            end
        end else begin
            if (ccnt == BIT_CLKS - 1) begin
                ccnt <= 0;
                if (bitn == 4'd9) begin
                    busy <= 1'b0; tx <= 1'b1;    // xong stop bit
                end else begin
                    bitn <= bitn + 1'b1;
                    tx   <= sh[bitn + 1];        // bit kế tiếp
                end
            end else ccnt <= ccnt + 1'b1;
        end
    end
endmodule
