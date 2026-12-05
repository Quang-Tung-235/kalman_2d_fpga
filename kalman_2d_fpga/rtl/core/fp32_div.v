`timescale 1ns/1ps
// ============================================================================
// fp32_div.v — Chia 2 số thực IEEE-754 32 bit: y = a / b
//   Chia phần định trị kiểu "chia lấy từng bit" (restoring), mỗi chu kỳ ra 1 bit thương.
//   Cần 26 bit thương = 24 bit (kể cả bit ẩn) + G + R; S = (số dư != 0).
//   Làm tròn round-to-nearest-even. Từ lúc start đến lúc done: 28 chu kỳ.
//   Subnormal coi như 0.
// ============================================================================
module fp32_div (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,      // xung 1 chu kỳ: bắt đầu chia
    input  wire [31:0] a,          // số bị chia
    input  wire [31:0] b,          // số chia
    output reg         done,       // xung 1 chu kỳ: y đã có kết quả
    output reg  [31:0] y
);
    localparam S_IDLE = 2'd0, S_RUN = 2'd1, S_RND = 2'd2;

    // ---------------- tách trường (tổ hợp) ----------------
    wire        sa = a[31], sb = b[31];
    wire [7:0]  ea = a[30:23], eb = b[30:23];
    wire        a_zero = (ea == 0), b_zero = (eb == 0);
    wire        a_inf  = (ea == 8'hFF) && (a[22:0] == 0);
    wire        b_inf  = (eb == 8'hFF) && (b[22:0] == 0);
    wire        a_nan  = (ea == 8'hFF) && (a[22:0] != 0);
    wire        b_nan  = (eb == 8'hFF) && (b[22:0] != 0);
    wire [23:0] ma = {1'b1, a[22:0]};
    wire [23:0] mb = {1'b1, b[22:0]};
    wire        a_lt_b = (ma < mb);       // nếu ma < mb thì nhân đôi số bị chia, giảm mũ 1

    reg  [1:0]  state;
    reg  [4:0]  cnt;                      // đếm số bit thương còn phải tính
    reg  [25:0] rem;                      // số dư (luôn < 2*mb)
    reg  [23:0] div;                      // số chia
    reg  [25:0] q;                        // thương
    reg         s;
    reg  signed [9:0] e;

    wire [25:0] diff = rem - {2'b00, div};
    wire        ge   = (rem >= {2'b00, div});

    // ---------------- làm tròn (tổ hợp) ----------------
    wire        stk   = (rem != 0);
    wire        rnd   = q[1] & (q[0] | stk | q[2]);
    wire [24:0] m_r   = {1'b0, q[25:2]} + {24'd0, rnd};
    wire        ovf   = m_r[24];
    wire signed [9:0] e_f = e + (ovf ? 10'sd1 : 10'sd0);
    wire [22:0] f_f   = ovf ? m_r[23:1] : m_r[22:0];

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; done <= 1'b0; y <= 32'd0;
            cnt <= 0; rem <= 0; div <= 0; q <= 0; s <= 0; e <= 0;
        end else begin
            done <= 1'b0;
            case (state)
            S_IDLE: if (start) begin
                s <= sa ^ sb;
                // Các trường hợp đặc biệt: trả kết quả ngay ở chu kỳ sau
                if (a_nan | b_nan | (a_zero & b_zero) | (a_inf & b_inf)) begin
                    y <= 32'h7FC00000; done <= 1'b1;
                end else if (a_inf | b_zero) begin
                    y <= {sa ^ sb, 8'hFF, 23'd0}; done <= 1'b1;
                end else if (a_zero | b_inf) begin
                    y <= {sa ^ sb, 31'd0}; done <= 1'b1;
                end else begin
                    e     <= $signed({2'b00, ea}) - $signed({2'b00, eb}) + 10'sd127
                             - (a_lt_b ? 10'sd1 : 10'sd0);
                    rem   <= a_lt_b ? {1'b0, ma, 1'b0} : {2'b00, ma};
                    div   <= mb;
                    q     <= 26'd0;
                    cnt   <= 5'd26;
                    state <= S_RUN;
                end
            end
            S_RUN: begin
                // 1 bit thương / chu kỳ: nếu rem >= div thì bit = 1 và trừ đi
                q   <= {q[24:0], ge};
                rem <= (ge ? diff : rem) << 1;
                cnt <= cnt - 5'd1;
                if (cnt == 5'd1) state <= S_RND;
            end
            S_RND: begin
                if (e_f >= 255)    y <= {s, 8'hFF, 23'd0};
                else if (e_f <= 0) y <= {s, 31'd0};
                else               y <= {s, e_f[7:0], f_f};
                done  <= 1'b1;
                state <= S_IDLE;
            end
            default: state <= S_IDLE;
            endcase
        end
    end
endmodule
