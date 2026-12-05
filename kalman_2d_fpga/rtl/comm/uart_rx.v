`timescale 1ns/1ps
// ============================================================================
// uart_rx.v — Nhận 1 byte UART 8N1 (1 start, 8 data LSB trước, 1 stop, không parity)
//   Lấy mẫu 16 lần mỗi bit: tick = CLK_HZ / (BAUD*16) = 50e6 / (115200*16) ≈ 27 chu kỳ
//   Đọc giá trị bit ở mẫu thứ 8 (giữa bit) -> chịu được lệch baud vài %.
//   Chân rx đi qua 2 flip-flop đồng bộ để chống metastability.
// ============================================================================
module uart_rx #(
    parameter CLK_HZ = 50_000_000,
    parameter BAUD   = 115_200
)(
    input  wire       clk,
    input  wire       rst_n,
    input  wire       rx,           // chân RX từ ngoài vào (không đồng bộ với clk)
    output reg  [7:0] data,
    output reg        valid,        // xung 1 chu kỳ khi có byte mới đúng khung
    output reg        frame_err     // xung 1 chu kỳ khi stop bit = 0
);
    localparam integer DIV = CLK_HZ / (BAUD * 16);           // = 27
    localparam S_IDLE = 2'd0, S_START = 2'd1, S_DATA = 2'd2, S_STOP = 2'd3;

    // ---- đồng bộ 2 FF (mặc định đường dây UART rảnh = 1) ----
    reg [1:0] sync;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) sync <= 2'b11;
        else        sync <= {sync[0], rx};
    wire rxs = sync[1];

    // ---- bộ tạo tick 16x ----
    reg [$clog2(DIV)-1:0] dcnt;
    reg                   tick;
    reg [1:0]             state;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin dcnt <= 0; tick <= 1'b0; end
        else if (state == S_IDLE) begin dcnt <= 0; tick <= 1'b0; end   // canh lại pha khi chờ start
        else if (dcnt == DIV - 1) begin dcnt <= 0; tick <= 1'b1; end
        else begin dcnt <= dcnt + 1'b1; tick <= 1'b0; end
    end

    // ---- FSM nhận ----
    reg [3:0] scnt;     // đếm tick trong 1 bit (0..15)
    reg [2:0] bitn;     // bit thứ mấy (0..7)
    reg [7:0] sh;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; scnt <= 0; bitn <= 0; sh <= 0;
            data <= 0; valid <= 1'b0; frame_err <= 1'b0;
        end else begin
            valid <= 1'b0; frame_err <= 1'b0;
            case (state)
            S_IDLE:  if (rxs == 1'b0) begin state <= S_START; scnt <= 0; end   // cạnh xuống = start
            S_START: if (tick) begin
                         if (scnt == 4'd7) begin                       // giữa start bit
                             if (rxs == 1'b0) begin state <= S_DATA; scnt <= 0; bitn <= 0; end
                             else state <= S_IDLE;                     // nhiễu, không phải start
                         end else scnt <= scnt + 1'b1;
                     end
            S_DATA:  if (tick) begin
                         if (scnt == 4'd15) begin                      // giữa bit dữ liệu
                             scnt <= 0;
                             sh   <= {rxs, sh[7:1]};                   // LSB đến trước
                             if (bitn == 3'd7) state <= S_STOP;
                             else bitn <= bitn + 1'b1;
                         end else scnt <= scnt + 1'b1;
                     end
            S_STOP:  if (tick) begin
                         if (scnt == 4'd15) begin                      // giữa stop bit
                             if (rxs) begin data <= sh; valid <= 1'b1; end
                             else frame_err <= 1'b1;
                             state <= S_IDLE;
                         end else scnt <= scnt + 1'b1;
                     end
            endcase
        end
    end
endmodule
