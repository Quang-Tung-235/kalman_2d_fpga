`timescale 1ns/1ps
// ============================================================================
// uart_diag_top.v — Chẩn đoán dây USB-UART trên header JP3 (GPIO[35:0])
//   Mặc định TẤT CẢ GPIO là ngõ vào (an toàn). Qua JTAG ("UDG0"):
//     probe [35:0]   chân nào đã có cạnh xuống từ lần xóa gần nhất (giữ)
//           [71:36]  mức logic hiện tại của 36 chân
//           [87:72]  số cạnh xuống trên GPIO[0]   [103:88] số cạnh xuống trên GPIO[1]
//     source [0]     xóa bộ nhớ cạnh/đếm
//            [6:1]   chỉ số chân để phát thử,  [7] bật phát: chân đó xuất liên tục byte 0x55
//                    ở 115200 baud 8N1 (kiểm tra chiều FPGA -> CP2102)
//   LEDR[0] = GPIO[0], LEDR[1] = GPIO[1] (sáng = mức 1), LEDR[17] nhịp tim
// ============================================================================
module uart_diag_top (
    input  wire        CLOCK_50,
    inout  wire [35:0] GPIO,
    output wire [17:0] LEDR
);
    wire clk = CLOCK_50;
    wire [7:0] src;
    wire [103:0] prb;

    // ---------------- phát thử 0x55 ----------------
    reg [8:0] div = 0;
    reg [3:0] bitn = 0;
    reg [9:0] sh = 10'h3FF;
    always @(posedge clk) begin
        if (div == 9'd433) begin
            div <= 0;
            if (bitn == 4'd9) begin bitn <= 0; sh <= {1'b1, 8'h55, 1'b0}; end   // stop,data,start (LSB trước)
            else begin bitn <= bitn + 4'd1; sh <= {1'b1, sh[9:1]}; end
        end else div <= div + 9'd1;
    end
    wire tx_line = sh[0];

    genvar g;
    generate for (g = 0; g < 36; g = g + 1) begin : g_io
        assign GPIO[g] = (src[7] && src[6:1] == g) ? tx_line : 1'bz;
    end endgenerate

    // ---------------- giám sát ----------------
    reg [35:0] s1 = 0, s2 = 0, s3 = 0, seen = 0;
    reg [15:0] c0 = 0, c1 = 0;
    reg [1:0]  clr_s = 0;
    always @(posedge clk) begin
        s1 <= GPIO; s2 <= s1; s3 <= s2;
        clr_s <= {clr_s[0], src[0]};
        if (clr_s[1]) begin seen <= 0; c0 <= 0; c1 <= 0; end
        else begin
            seen <= seen | (s3 & ~s2);
            if (s3[0] & ~s2[0]) c0 <= c0 + 16'd1;
            if (s3[1] & ~s2[1]) c1 <= c1 + 16'd1;
        end
    end
    assign prb = {c1, c0, s2, seen};

    altsource_probe #(
        .sld_auto_instance_index("YES"), .sld_instance_index(0), .instance_id("UDG0"),
        .probe_width(104), .source_width(8), .source_initial_value("0"),
        .enable_metastability("NO")
    ) u_issp (.probe(prb), .source(src));

    reg [24:0] hb = 0;
    always @(posedge clk) hb <= hb + 25'd1;
    assign LEDR = {hb[24], 15'd0, s2[1], s2[0]};
endmodule
