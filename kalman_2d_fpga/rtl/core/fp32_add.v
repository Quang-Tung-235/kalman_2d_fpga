`timescale 1ns/1ps
// ============================================================================
// fp32_add.v — Cộng / trừ 2 số thực IEEE-754 32 bit
//   y = a + b (sub = 0)  hoặc  y = a - b (sub = 1)
//   Làm tròn round-to-nearest-even, dùng 3 bit phụ G (guard), R (round), S (sticky).
//   Độ trễ cố định: 3 chu kỳ clock, mỗi chu kỳ nhận 1 cặp mới.
//   Subnormal coi như 0 (flush-to-zero).
// ============================================================================
module fp32_add (
    input  wire        clk,
    input  wire [31:0] a,
    input  wire [31:0] b,
    input  wire        sub,
    output reg  [31:0] y
);
    // ======================= Tầng 0 (tổ hợp) =======================
    // 1) Tách trường. Phép trừ = cộng với b đổi dấu.
    wire        sa = a[31];
    wire        sb = b[31] ^ sub;
    wire [7:0]  ea = a[30:23], eb = b[30:23];
    wire        a_zero = (ea == 8'd0), b_zero = (eb == 8'd0);
    wire [22:0] fa = a_zero ? 23'd0 : a[22:0];
    wire [22:0] fb = b_zero ? 23'd0 : b[22:0];
    wire a_nan = (ea == 8'hFF) && (a[22:0] != 0);
    wire b_nan = (eb == 8'hFF) && (b[22:0] != 0);
    wire a_inf = (ea == 8'hFF) && (a[22:0] == 0);
    wire b_inf = (eb == 8'hFF) && (b[22:0] == 0);

    // 2) Đổi chỗ để X là số có trị tuyệt đối lớn hơn (|X| >= |Y|).
    wire        swap = {eb, fb} > {ea, fa};
    wire        sx = swap ? sb : sa;
    wire        sy = swap ? sa : sb;
    wire [7:0]  ex = swap ? eb : ea;
    wire [7:0]  ey = swap ? ea : eb;
    wire [23:0] mx = swap ? {~b_zero, fb} : {~a_zero, fa};   // thêm bit ẩn
    wire [23:0] my = swap ? {~a_zero, fa} : {~b_zero, fb};
    wire [7:0]  d  = ex - ey;                                 // chênh lệch mũ

    // 3) Dịch Y sang phải d bit cho cùng mũ với X. Định dạng 27 bit:
    //    [26] bit ẩn | [25:3] 23 bit phân số | [2] G | [1] R | [0] S
    wire [26:0] my_ext = {my, 3'b000};
    wire        big    = (d >= 8'd27);
    wire [26:0] my_sh  = big ? 27'd0 : (my_ext >> d);
    wire [26:0] lost   = big ? {27{1'b1}} : ~({27{1'b1}} << d);  // các bit bị đẩy ra
    wire        stk    = |(my_ext & lost);
    wire [26:0] my_al  = {my_sh[26:1], my_sh[0] | stk};

    wire nan0  = a_nan | b_nan | (a_inf & b_inf & (sa != sb));
    wire inf0  = a_inf | b_inf;
    wire infs0 = a_inf ? sa : sb;

    // ======================= Tầng 1: thanh ghi =======================
    reg        sx1, sy1, nan1, inf1, infs1;
    reg [7:0]  ex1;
    reg [26:0] mx1, my1;
    always @(posedge clk) begin
        sx1 <= sx;  sy1 <= sy;  ex1 <= ex;
        mx1 <= {mx, 3'b000};
        my1 <= my_al;
        nan1 <= nan0; inf1 <= inf0; infs1 <= infs0;
    end

    // 4) Cộng (cùng dấu) hoặc trừ (khác dấu). Vì |X| >= |Y| nên hiệu không âm.
    wire [27:0] sum = (sx1 == sy1) ? ({1'b0, mx1} + {1'b0, my1})
                                   : ({1'b0, mx1} - {1'b0, my1});

    // ======================= Tầng 2: thanh ghi =======================
    reg        s2, zs2, nan2, inf2, infs2;
    reg [7:0]  e2;
    reg [27:0] sum2;
    always @(posedge clk) begin
        s2   <= sx1;
        zs2  <= (sx1 == sy1) ? sx1 : 1'b0;   // dấu khi kết quả đúng bằng 0
        e2   <= ex1;
        sum2 <= sum;
        nan2 <= nan1; inf2 <= inf1; infs2 <= infs1;
    end

    // 5) Chuẩn hoá: có nhớ -> dịch phải 1; không nhớ -> dịch trái theo số 0 đầu.
    function [4:0] clz27;                     // đếm số bit 0 đứng đầu (27 bit)
        input [26:0] v;
        integer k;
        reg found;
        begin
            clz27 = 5'd27;
            found = 1'b0;
            for (k = 26; k >= 0; k = k - 1)
                if (!found && v[k]) begin
                    clz27 = 5'd26 - k[4:0];
                    found = 1'b1;
                end
        end
    endfunction

    wire        carry = sum2[27];
    wire [4:0]  lz    = clz27(sum2[26:0]);
    wire [26:0] m_n   = carry ? {sum2[27:2], sum2[1] | sum2[0]}
                              : (sum2[26:0] << lz);
    wire signed [9:0] e_n = carry ? ($signed({2'b00, e2}) + 10'sd1)
                                  : ($signed({2'b00, e2}) - $signed({5'd0, lz}));

    // 6) Làm tròn: round_up = G & (R | S | LSB)
    wire        rnd   = m_n[2] & (m_n[1] | m_n[0] | m_n[3]);
    wire [24:0] m_r   = {1'b0, m_n[26:3]} + {24'd0, rnd};
    wire        ovf   = m_r[24];
    wire signed [9:0] e_f = e_n + (ovf ? 10'sd1 : 10'sd0);
    wire [22:0] f_f   = ovf ? m_r[23:1] : m_r[22:0];
    wire        is_zero = (sum2 == 28'd0);

    // ======================= Tầng 3: thanh ghi kết quả =======================
    always @(posedge clk) begin
        if (nan2)             y <= 32'h7FC00000;
        else if (inf2)        y <= {infs2, 8'hFF, 23'd0};
        else if (is_zero)     y <= {zs2, 31'd0};
        else if (e_f >= 255)  y <= {s2, 8'hFF, 23'd0};
        else if (e_f <= 0)    y <= {s2, 31'd0};
        else                  y <= {s2, e_f[7:0], f_f};
    end
endmodule
