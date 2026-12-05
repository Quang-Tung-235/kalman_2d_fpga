`timescale 1ns/1ps
// ============================================================================
// packet_parser.v — Giải gói PC -> FPGA (11 byte)
//
//   byte:  0    1    2..5          6..9          10
//          AA   55   X (float32)   Y (float32)   CS = XOR 8 byte payload
//   Float32 gửi little-endian (Python struct.pack('<ff', x, y)): byte thấp đến trước.
//
//   Gói đúng  -> pkt_valid (xung), z_x, z_y, meas_valid
//   Sai CS    -> pkt_err (xung), bỏ gói, lõi Kalman giữ nguyên trạng thái
//   X là NaN  -> meas_valid = 0: PC báo "không thấy vật" -> lõi chỉ dự đoán
// ============================================================================
module packet_parser (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [7:0]  rx_data,
    input  wire        rx_valid,
    output reg         pkt_valid,
    output reg         pkt_err,
    output reg  [31:0] z_x,
    output reg  [31:0] z_y,
    output reg         meas_valid
);
    localparam S_H1 = 2'd0, S_H2 = 2'd1, S_PAY = 2'd2, S_CS = 2'd3;

    reg [1:0]  state;
    reg [2:0]  cnt;          // byte payload thứ mấy (0..7)
    reg [63:0] pay;          // 8 byte payload
    reg [7:0]  cs;           // XOR dồn

    wire [63:0] pay_n = {rx_data, pay[63:8]};   // byte mới vào phía cao, dịch xuống
    wire        x_nan = (pay[30:23] == 8'hFF) && (pay[22:0] != 0);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_H1; cnt <= 0; pay <= 0; cs <= 0;
            pkt_valid <= 1'b0; pkt_err <= 1'b0;
            z_x <= 0; z_y <= 0; meas_valid <= 1'b1;
        end else begin
            pkt_valid <= 1'b0; pkt_err <= 1'b0;
            if (rx_valid) begin
                case (state)
                S_H1:  if (rx_data == 8'hAA) state <= S_H2;
                S_H2:  if (rx_data == 8'h55) begin state <= S_PAY; cnt <= 0; cs <= 0; end
                       else if (rx_data != 8'hAA) state <= S_H1;   // AA AA 55 vẫn bắt được
                S_PAY: begin
                           pay <= pay_n;
                           cs  <= cs ^ rx_data;
                           cnt <= cnt + 1'b1;
                           if (cnt == 3'd7) state <= S_CS;
                       end
                S_CS:  begin
                           if (rx_data == cs) begin
                               z_x        <= pay[31:0];      // byte 2..5
                               z_y        <= pay[63:32];     // byte 6..9
                               meas_valid <= ~x_nan;
                               pkt_valid  <= 1'b1;
                           end else
                               pkt_err <= 1'b1;
                           state <= S_H1;
                       end
                endcase
            end
        end
    end
endmodule
