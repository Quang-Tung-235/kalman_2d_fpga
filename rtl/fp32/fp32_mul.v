`timescale 1ns/1ps
// ============================================================================
// fp32_mul.v — Nhân 2 số thực IEEE-754 32 bit (single precision)
//   y = a * b, làm tròn "gần nhất, hoà thì về chẵn" (round-to-nearest-even)
//   Độ trễ cố định: 2 chu kỳ clock (2 tầng pipeline), mỗi chu kỳ nhận 1 cặp mới.
//   Số subnormal coi như 0 (flush-to-zero). Có xử lý 0, vô cùng, NaN.
// ============================================================================
module fp32_mul (
    input  wire        clk,
    input  wire [31:0] a,
    input  wire [31:0] b,
    output reg  [31:0] y
);
    // ---------------- Tầng 0 (tổ hợp): tách 3 trường ----------------
    wire        sa = a[31],        sb = b[31];
    wire [7:0]  ea = a[30:23],     eb = b[30:23];
    wire [22:0] fa = a[22:0],      fb = b[22:0];

    wire a_zero = (ea == 8'd0);                    // 0 hoặc subnormal
    wire b_zero = (eb == 8'd0);
    wire a_inf  = (ea == 8'hFF) && (fa == 23'd0);
    wire b_inf  = (eb == 8'hFF) && (fb == 23'd0);
    wire a_nan  = (ea == 8'hFF) && (fa != 23'd0);
    wire b_nan  = (eb == 8'hFF) && (fb != 23'd0);

    // ---------------- Tầng 1: nhân phần định trị 24x24 bit ----------------
    reg        s1;
    reg [9:0]  e1;          // mũ tạm = ea + eb - 127 (số có dấu 10 bit)
    reg [47:0] p1;          // tích 48 bit, giá trị trong [1, 4)
    reg        zero1, inf1, nan1;

    always @(posedge clk) begin
        s1    <= sa ^ sb;
        e1    <= {2'b00, ea} + {2'b00, eb} - 10'd127;
        p1    <= {1'b1, fa} * {1'b1, fb};
        nan1  <= a_nan | b_nan | (a_inf & b_zero) | (b_inf & a_zero);
        inf1  <= a_inf | b_inf;
        zero1 <= a_zero | b_zero;
    end

    // ---------------- Tầng 2 (tổ hợp): chuẩn hoá + làm tròn ----------------
    wire               top   = p1[47];                      // tích >= 2 ?
    wire [23:0]        m_pre = top ? p1[47:24] : p1[46:23]; // 24 bit, kể cả bit ẩn
    wire               g     = top ? p1[23]    : p1[22];    // bit guard
    wire               st    = top ? |p1[22:0] : |p1[21:0]; // sticky
    wire signed [9:0]  e_pre = $signed(e1) + (top ? 10'sd1 : 10'sd0);

    wire               rnd   = g & (st | m_pre[0]);         // round-to-nearest-even
    wire [24:0]        m_rnd = {1'b0, m_pre} + {24'd0, rnd};
    wire               ovf_m = m_rnd[24];                   // 1.11..1 + 1 = 10.00..0
    wire signed [9:0]  e_fin = e_pre + (ovf_m ? 10'sd1 : 10'sd0);
    wire [22:0]        f_fin = ovf_m ? m_rnd[23:1] : m_rnd[22:0];

    always @(posedge clk) begin
        if (nan1)              y <= 32'h7FC00000;            // NaN
        else if (inf1)         y <= {s1, 8'hFF, 23'd0};      // vô cùng
        else if (zero1)        y <= {s1, 31'd0};             // 0 có dấu
        else if (e_fin >= 255) y <= {s1, 8'hFF, 23'd0};      // tràn trên
        else if (e_fin <= 0)   y <= {s1, 31'd0};             // quá nhỏ -> 0
        else                   y <= {s1, e_fin[7:0], f_fin};
    end
endmodule
