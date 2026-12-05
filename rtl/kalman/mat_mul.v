`timescale 1ns/1ps
// ============================================================================
// mat_mul.v — Bộ nhân ma trận dùng chung (time-sharing), theo hình 3, 4 của bài báo
//
//   Bên trong: 4 bộ nhân FP32 + cây cộng 2 tầng (2 bộ cộng rồi 1 bộ cộng).
//   Mỗi chu kỳ đưa vào 1 "lượt" (issue); kết quả của lượt ra sau LAT = 8 chu kỳ.
//
//   Ma trận vào luôn đặt trong khung 4x4: phần tử (r,c) nằm ở bit [32*(4r+c) +: 32].
//   Ma trận nhỏ hơn (4x2, 2x2, 4x1, 2x1) đặt ở góc trên-trái, chỗ thừa = 0.
//
//   3 chế độ MUX (mode):
//     0: C[r][c] = sum_k A[r][k]*B[k][c]          -> 1 phần tử / lượt (c0)
//        dùng cho 4x4·4x4 (16 lượt) và 4x4·4x1 (4 lượt, c = 0)
//     1: C[r][0], C[r][1] với A là 4x2, B là 2x2  -> 2 phần tử / lượt (c0, c1)
//        dùng cho K = P⁻Hᵀ · S⁻¹ (4 lượt)
//     2: C[r][0], C[r+1][0] với A là 4x2, B là 2x1 -> 2 phần tử / lượt (c0, c1)
//        dùng cho K·z và K·(Hx̂⁻) (2 lượt)
//   sel_a = chỉ số hàng r (sel_mode_A), sel_b = chỉ số cột c (sel_mode_B).
//   tag đi kèm lượt và ra cùng kết quả, để bộ điều khiển biết ghi kết quả vào đâu.
// ============================================================================
module mat_mul #(
    parameter TAGW = 7
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             in_valid,
    input  wire [1:0]       mode,
    input  wire [1:0]       sel_a,
    input  wire [1:0]       sel_b,
    input  wire [511:0]     A,
    input  wire [511:0]     B,
    input  wire [TAGW-1:0]  in_tag,
    output wire             out_valid,
    output wire [31:0]      c0,
    output wire [31:0]      c1,
    output wire [TAGW-1:0]  out_tag
);
    localparam LAT_MUL = 2, LAT_ADD = 3;
    localparam LAT = LAT_MUL + 2 * LAT_ADD;          // = 8

    // Lấy phần tử (r,c) của ma trận 4x4 dạng phẳng
    function [31:0] el;
        input [511:0] M;
        input [1:0]   r;
        input [1:0]   c;
        begin
            el = M[32 * (4 * r + c) +: 32];
        end
    endfunction

    // ---------------- MUX chọn toán hạng cho 4 bộ nhân ----------------
    reg [31:0] a0, a1, a2, a3, b0, b1, b2, b3;
    wire [1:0] r1 = sel_a + 2'd1;
    always @* begin
        case (mode)
        2'd1: begin   // 1 hàng của A (4x2) x 2 cột của B (2x2)
            a0 = el(A, sel_a, 0); a1 = el(A, sel_a, 1);
            a2 = el(A, sel_a, 0); a3 = el(A, sel_a, 1);
            b0 = el(B, 0, 0);     b1 = el(B, 1, 0);
            b2 = el(B, 0, 1);     b3 = el(B, 1, 1);
        end
        2'd2: begin   // 2 hàng của A (4x2) x 1 cột của B (2x1)
            a0 = el(A, sel_a, 0); a1 = el(A, sel_a, 1);
            a2 = el(A, r1, 0);    a3 = el(A, r1, 1);
            b0 = el(B, 0, 0);     b1 = el(B, 1, 0);
            b2 = el(B, 0, 0);     b3 = el(B, 1, 0);
        end
        default: begin // hàng sel_a của A x cột sel_b của B
            a0 = el(A, sel_a, 0); a1 = el(A, sel_a, 1);
            a2 = el(A, sel_a, 2); a3 = el(A, sel_a, 3);
            b0 = el(B, 0, sel_b); b1 = el(B, 1, sel_b);
            b2 = el(B, 2, sel_b); b3 = el(B, 3, sel_b);
        end
        endcase
    end

    // ---------------- 4 bộ nhân + cây cộng ----------------
    wire [31:0] p0, p1, p2, p3, s01, s23, s0123;
    fp32_mul u_m0 (.clk(clk), .a(a0), .b(b0), .y(p0));
    fp32_mul u_m1 (.clk(clk), .a(a1), .b(b1), .y(p1));
    fp32_mul u_m2 (.clk(clk), .a(a2), .b(b2), .y(p2));
    fp32_mul u_m3 (.clk(clk), .a(a3), .b(b3), .y(p3));
    fp32_add u_a01 (.clk(clk), .a(p0),  .b(p1),  .sub(1'b0), .y(s01));
    fp32_add u_a23 (.clk(clk), .a(p2),  .b(p3),  .sub(1'b0), .y(s23));
    fp32_add u_a03 (.clk(clk), .a(s01), .b(s23), .sub(1'b0), .y(s0123));

    // Tổng tầng 1 (s01, s23) có sớm hơn LAT_ADD chu kỳ -> trễ thêm cho thẳng hàng
    reg [31:0] s01_d [0:LAT_ADD-1];
    reg [31:0] s23_d [0:LAT_ADD-1];
    integer i, j;                                     // mỗi always dùng 1 biến lặp riêng
    always @(posedge clk) begin
        s01_d[0] <= s01;
        s23_d[0] <= s23;
        for (i = 1; i < LAT_ADD; i = i + 1) begin
            s01_d[i] <= s01_d[i-1];
            s23_d[i] <= s23_d[i-1];
        end
    end

    // ---------------- valid / tag / mode đi song song với dữ liệu ----------------
    reg [LAT-1:0]  v_sr;
    reg [TAGW-1:0] tag_sr  [0:LAT-1];
    reg [1:0]      mode_sr [0:LAT-1];
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) v_sr <= {LAT{1'b0}};
        else        v_sr <= {v_sr[LAT-2:0], in_valid};
    end
    always @(posedge clk) begin
        tag_sr[0]  <= in_tag;
        mode_sr[0] <= mode;
        for (j = 1; j < LAT; j = j + 1) begin
            tag_sr[j]  <= tag_sr[j-1];
            mode_sr[j] <= mode_sr[j-1];
        end
    end

    assign out_valid = v_sr[LAT-1];
    assign out_tag   = tag_sr[LAT-1];
    assign c0 = (mode_sr[LAT-1] == 2'd0) ? s0123 : s01_d[LAT_ADD-1];
    assign c1 = s23_d[LAT_ADD-1];
endmodule
