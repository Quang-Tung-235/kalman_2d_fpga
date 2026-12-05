`timescale 1ns/1ps
// ============================================================================
// hex7seg.v — Giải mã LED 7 đoạn (DE2i-150: tích cực MỨC THẤP, seg[0]=a ... seg[6]=g)
//   sym 0..15 : chữ số hex 0..F
//   sym 16    : tắt          17 : '-'        18 : 'P'        19 : 'r'
//   sym 20    : 'o'          21 : 'n'        22 : 'L'        23 : 'H'
// ============================================================================
module hex7seg (
    input  wire [4:0] sym,
    output reg  [6:0] seg
);
    reg [6:0] on;   // 1 = đoạn sáng
    always @* begin
        case (sym)
        5'd0:  on = 7'h3F;  5'd1:  on = 7'h06;  5'd2:  on = 7'h5B;  5'd3:  on = 7'h4F;
        5'd4:  on = 7'h66;  5'd5:  on = 7'h6D;  5'd6:  on = 7'h7D;  5'd7:  on = 7'h07;
        5'd8:  on = 7'h7F;  5'd9:  on = 7'h6F;  5'd10: on = 7'h77;  5'd11: on = 7'h7C;
        5'd12: on = 7'h39;  5'd13: on = 7'h5E;  5'd14: on = 7'h79;  5'd15: on = 7'h71;
        5'd17: on = 7'h40;  5'd18: on = 7'h73;  5'd19: on = 7'h50;  5'd20: on = 7'h5C;
        5'd21: on = 7'h54;  5'd22: on = 7'h38;  5'd23: on = 7'h76;
        default: on = 7'h00;
        endcase
        seg = ~on;
    end
endmodule

// ============================================================================
// bin2bcd16 — Nhị phân 16 bit -> 5 chữ số BCD (double dabble, tổ hợp)
// ============================================================================
module bin2bcd16 (
    input  wire [15:0] bin,
    output wire [19:0] bcd     // [19:16] chục nghìn ... [3:0] đơn vị
);
    reg [35:0] s;
    integer i, k;
    always @* begin
        s = {20'd0, bin};
        for (i = 0; i < 16; i = i + 1) begin
            for (k = 0; k < 5; k = k + 1)
                if (s[16 + 4*k +: 4] >= 4'd5) s[16 + 4*k +: 4] = s[16 + 4*k +: 4] + 4'd3;
            s = s << 1;
        end
    end
    assign bcd = s[35:16];
endmodule
