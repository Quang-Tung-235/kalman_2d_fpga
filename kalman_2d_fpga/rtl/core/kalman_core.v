`timescale 1ns/1ps
// ============================================================================
// kalman_core.v — Lõi Kalman 2D số thực FP32 (phiên bản v2)
//
//   Trạng thái x = [x, vx, y, vy]ᵀ, mô hình vận tốc không đổi, Δt = DT.
//   Cải tiến v2:
//     - Khởi tạo track từ phép đo hợp lệ đầu tiên (trk): x̂ = [zx, 0, zy, 0],
//       P = diag(R_DIAG, PV0, R_DIAG, PV0).
//     - Ma trận nhiễu quá trình Q đầy đủ từng trục: Q_PP, Q_PV, Q_VV.
//     - Bỏ bước det(S): tính trực tiếp S⁻¹ = diag(1/S00, 1/S11).
//     - Innovation gating: e = z − Hx̂⁻, d² = ex²·Si0 + ey²·Si1, so sánh GATE;
//       loại tối đa MAX_REJ mẫu liên tiếp (rej_cnt, cờ ra gated).
//     - Cập nhật trạng thái dùng x̂ = x̂⁻ + K·e (song song với P = P⁻ − (KH)P⁻).
//     - Thanh ghi chọn toán hạng riêng (mm1_sel, mm2_sel, a1_sel) để tránh
//       giải mã state trên đường găng vào fp32_add / fp32_mul.
// ============================================================================
module kalman_core #(
    parameter [31:0]  DT      = 32'h3F800000,   // Δt  = 1.0
    parameter [31:0]  R_DIAG  = 32'h42480000,   // R   = 50.0 · I2
    parameter [31:0]  Q_PP    = 32'h3E400000,   // Q(0,0), Q(2,2) = 0.1875  (DWNA q=0.75: q·dt⁴/4)
    parameter [31:0]  Q_PV    = 32'h3EC00000,   // Q(0,1),(1,0),(2,3),(3,2) = 0.375 (q·dt³/2)
    parameter [31:0]  Q_VV    = 32'h3F400000,   // Q(1,1), Q(3,3) = 0.75 (q·dt²)
    parameter [31:0]  PV0     = 32'h427A0000,   // P0 vận tốc = 62.5
    parameter [31:0]  GATE    = 32'h42960000,   // ngưỡng d² = 75.0 (tinh chỉnh, results/v2/tuning.md); 0/+inf = tắt
    parameter integer MAX_REJ = 2               // số mẫu liên tiếp tối đa bị loại
)(
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,         // xung 1 chu kỳ: có mẫu đo mới
    input  wire        meas_valid,    // 0 = mất mẫu đo -> chỉ dự đoán
    input  wire [31:0] z_x,
    input  wire [31:0] z_y,
    output reg         done,          // xung 1 chu kỳ: x̂_k đã sẵn sàng
    output wire        busy,
    output wire [31:0] x_est,
    output wire [31:0] vx_est,
    output wire [31:0] y_est,
    output wire [31:0] vy_est,
    output reg  [2:0]  step,          // bước đang chạy (0 = rảnh)
    output reg  [15:0] cycles,        // số chu kỳ của lần lọc vừa xong
    output reg         gated,         // 1 = mẫu vừa xong bị loại bởi gate
    output reg         trk            // 1 = track đã khởi tạo
);
    localparam [31:0] ONE  = 32'h3F800000;
    localparam [31:0] ZERO = 32'h00000000;
    localparam [31:0] REJ_LIMIT = (MAX_REJ <= 0) ? 32'd0 :
                                  (MAX_REJ > 65535) ? 32'd65535 : MAX_REJ;

    // ------------------------------------------------------------------
    // Trạng thái FSM
    // ------------------------------------------------------------------
    localparam [3:0] ST_IDLE = 4'd0,
                     ST_S1   = 4'd1,   // A·x̂ (mm1) || A·P (mm2)
                     ST_S2   = 4'd2,   // (AP)·Aᵀ (mm2)
                     ST_S2A  = 4'd3,   // P⁻ = APAᵀ + Q (add1)
                     ST_S3A  = 4'd4,   // S = HP⁻Hᵀ + R (add1) || e = z − Hx̂⁻ (add2)
                     ST_S4   = 4'd5,   // S⁻¹ = 1/S00, 1/S11 (div0, div1) || ex², ey² (mm1)
                     ST_S5   = 4'd6,   // K = P⁻Hᵀ·S⁻¹ (mm2) || d² = ex²·Si0 + ey²·Si1 (mm1)
                     ST_S6   = 4'd7,   // K·e (mm1) -> add3 || (KH)·P⁻ (mm2) -> add1
                     ST_DONE = 4'd8;

    // Đích ghi kết quả của mm1/mm2 (nằm trong tag)
    localparam [2:0] D_XP  = 3'd0, D_ESQ  = 3'd1, D_D2 = 3'd2, D_KE = 3'd3,
                     D_AP  = 3'd4, D_APAT = 3'd5, D_K  = 3'd6, D_KHP = 3'd7;

    // Bộ chọn toán hạng đã đăng ký cho MUX (giảm đường găng)
    localparam [1:0] MM1_AX = 2'd0, MM1_ESQ  = 2'd1, MM1_D2 = 2'd2, MM1_KE  = 2'd3;
    localparam [1:0] MM2_AP = 2'd0, MM2_APAT = 2'd1, MM2_K  = 2'd2, MM2_KHP = 2'd3;
    localparam [1:0] A1_Q   = 2'd0, A1_S     = 2'd1, A1_UPD = 2'd2;

    reg [3:0]  state;
    reg [4:0]  idx;
    reg [4:0]  infl1, infl2;
    reg        mv;
    reg        d0_ok, d1_ok;
    reg [1:0]  xph, pph;
    reg [15:0] cnt;
    reg [15:0] rej_cnt;
    reg        gated_r;
    reg [1:0]  mm1_sel, mm2_sel, a1_sel;
    reg        a1_sub_r;

    // ------------------------------------------------------------------
    // Thanh ghi dữ liệu
    // ------------------------------------------------------------------
    reg [31:0] xh   [0:3];    // x̂_{k-1} -> x̂_k
    reg [31:0] P    [0:15];   // P_{k-1} -> P_k
    reg [31:0] xp   [0:3];    // x̂⁻
    reg [31:0] AP   [0:15];   // A·P
    reg [31:0] APAt [0:15];   // A·P·Aᵀ
    reg [31:0] Pp   [0:15];   // P⁻
    reg [31:0] Sm   [0:3];    // S (2x2): 00, 01, 10, 11
    reg [31:0] Si0, Si1;      // S⁻¹ chéo: 1/S00, 1/S11
    reg [31:0] e_r  [0:1];    // innovation e = [ex, ey]
    reg [31:0] ex2, ey2;      // ex², ey²
    reg [31:0] d2;            // d² = ex²·Si0 + ey²·Si1
    reg [31:0] K    [0:7];    // K (4x2): K[2i+j]
    reg [31:0] Ke   [0:3];    // K·e
    reg [31:0] KHP  [0:15];   // (KH)·P⁻
    reg [31:0] zx, zy;

    // ------------------------------------------------------------------
    // Trải phẳng thanh ghi thành bus 4x4 (512 bit)
    // ------------------------------------------------------------------
    wire [511:0] A_c, At_c, Q_c, P_f, AP_f, APAt_f, Pp_f, KHP_f, K_f;
    wire [511:0] xh_col, e_col, esq_mat, d2A_f, d2B_f, Si_f, xp_col;
    wire [127:0] xp_v, Ke_v;

    genvar g;
    generate
        for (g = 0; g < 16; g = g + 1) begin : g_flat
            // A = [1 Δt 0 0; 0 1 0 0; 0 0 1 Δt; 0 0 0 1]
            assign A_c[32*g +: 32]  = (g == 0 || g == 5 || g == 10 || g == 15) ? ONE :
                                      (g == 1 || g == 11) ? DT : ZERO;
            assign At_c[32*g +: 32] = (g == 0 || g == 5 || g == 10 || g == 15) ? ONE :
                                      (g == 4 || g == 14) ? DT : ZERO;
            // Q đầy đủ từng trục: (0,0),(2,2)=Q_PP; (1,1),(3,3)=Q_VV; (0,1),(1,0),(2,3),(3,2)=Q_PV
            assign Q_c[32*g +: 32]  = (g == 0 || g == 10) ? Q_PP :
                                      (g == 5 || g == 15) ? Q_VV :
                                      (g == 1 || g == 4 || g == 11 || g == 14) ? Q_PV : ZERO;
            assign P_f[32*g +: 32]    = P[g];
            assign AP_f[32*g +: 32]   = AP[g];
            assign APAt_f[32*g +: 32] = APAt[g];
            assign Pp_f[32*g +: 32]   = Pp[g];
            assign KHP_f[32*g +: 32]  = KHP[g];
            // K (4x2) đặt ở cột 0,1 của khung 4x4
            assign K_f[32*g +: 32]    = (g % 4 < 2) ? K[2*(g/4) + (g%2)] : ZERO;
            // vectơ 4x1 đặt ở cột 0
            assign xh_col[32*g +: 32] = (g % 4 == 0) ? xh[g/4] : ZERO;
            assign xp_col[32*g +: 32] = (g % 4 == 0) ? xp[g/4] : ZERO;
            // e (2x1) ở (0,0), (1,0)
            assign e_col[32*g +: 32]  = (g == 0) ? e_r[0] : (g == 4) ? e_r[1] : ZERO;
            // esq_mat: (0,0)=ex, (1,1)=ey -> mm1 mode 0: (0,0)->ex², (1,1)->ey²
            assign esq_mat[32*g +: 32] = (g == 0) ? e_r[0] : (g == 5) ? e_r[1] : ZERO;
            // d² = ex²·Si0 + ey²·Si1: hàng 0 của d2A = [ex2, ey2, 0, 0], cột 0 của d2B = [Si0, Si1, 0, 0]
            assign d2A_f[32*g +: 32]  = (g == 0) ? ex2 : (g == 1) ? ey2 : ZERO;
            assign d2B_f[32*g +: 32]  = (g == 0) ? Si0 : (g == 4) ? Si1 : ZERO;
            // S⁻¹ chéo 2x2 ở (0,0), (1,1)
            assign Si_f[32*g +: 32]   = (g == 0) ? Si0 : (g == 5) ? Si1 : ZERO;
        end
        for (g = 0; g < 4; g = g + 1) begin : g_vec
            assign xp_v[32*g +: 32] = xp[g];
            assign Ke_v[32*g +: 32] = Ke[g];
        end
    endgenerate

    // ------------------------------------------------------------------
    // Biến đổi vị trí: chỉ là nối dây
    // ------------------------------------------------------------------
    wire [511:0] PHt_f, KH_f, Hx_f;
    wire [127:0] HPHt_v;
    positional_transform u_pt (
        .Pp(Pp_f), .K(K_f), .xp(xp_col),
        .PHt(PHt_f), .HPHt(HPHt_v), .KH(KH_f), .Hx(Hx_f)
    );

    // ------------------------------------------------------------------
    // So sánh ngưỡng gate (FP32 dương dùng so sánh số nguyên 31 bit)
    //   GATE = 0, âm, +inf hoặc NaN -> tắt gate
    // ------------------------------------------------------------------
    wire gate_en  = !GATE[31] && (GATE[30:0] != 31'd0) && (GATE[30:23] != 8'hFF);
    wire d2_invalid = (d2[30:23] == 8'hFF);
    wire d2_gt    = !d2[31] && (d2[30:0] > GATE[30:0]);
    wire do_gate  = gate_en && !d2_invalid && d2_gt && ({16'd0, rej_cnt} < REJ_LIMIT);

    // Chốt tính hợp lệ cùng tọa độ khi nhận start, trước đường tính toán FP32.
    wire sample_valid = meas_valid && (z_x[30:23] != 8'hFF) && (z_y[30:23] != 8'hFF);

    // ------------------------------------------------------------------
    // MUX toán hạng cho các khối dùng chung
    //   Dữ liệu A/B được chọn bởi thanh ghi 2-bit mm1_sel, mm2_sel, a1_sel
    // ------------------------------------------------------------------
    wire         mm1_ov, mm2_ov;
    wire [31:0]  mm1_c0, mm1_c1, mm2_c0, mm2_c1;
    wire [6:0]   mm1_ot, mm2_ot;
    wire         a1_ov, a2_ov, a3_ov;
    wire [511:0] a1_y;
    wire [127:0] a2_y, a3_y;
    wire         d0_done, d1_done;
    wire [31:0]  d0_y, d1_y;
    wire         mm_idle = (infl1 == 5'd0) && (infl2 == 5'd0);

    reg          mm1_v, mm2_v;
    reg  [1:0]   mm1_mode, mm2_mode, mm1_sa, mm1_sb, mm2_sa, mm2_sb;
    reg  [511:0] mm1_A, mm1_B, mm2_A, mm2_B;
    reg  [6:0]   mm1_tag, mm2_tag;

    reg          a1_v, a2_v, a3_v;
    reg  [511:0] a1_a, a1_b;
    reg          d_start;

    // MUX dữ liệu theo thanh ghi chọn 2-bit
    always @* begin
        case (mm1_sel)
        MM1_AX:  begin mm1_A = A_c;     mm1_B = xh_col;  end
        MM1_ESQ: begin mm1_A = esq_mat; mm1_B = esq_mat; end
        MM1_D2:  begin mm1_A = d2A_f;   mm1_B = d2B_f;   end
        default: begin mm1_A = K_f;     mm1_B = e_col;   end
        endcase

        case (mm2_sel)
        MM2_AP:   begin mm2_A = A_c;   mm2_B = P_f;  end
        MM2_APAT: begin mm2_A = AP_f;  mm2_B = At_c; end
        MM2_K:    begin mm2_A = PHt_f; mm2_B = Si_f; end
        default:  begin mm2_A = KH_f;  mm2_B = Pp_f; end
        endcase

        case (a1_sel)
        A1_Q:    begin a1_a = APAt_f;           a1_b = Q_c; end
        A1_S:    begin a1_a = {384'd0, HPHt_v}; a1_b = {384'd0, R_DIAG, ZERO, ZERO, R_DIAG}; end
        default: begin a1_a = Pp_f;             a1_b = KHP_f; end
        endcase
    end

    // Tín hiệu điều khiển phát lượt theo state + idx
    always @* begin
        mm1_v = 1'b0; mm1_mode = 2'd0; mm1_sa = idx[1:0]; mm1_sb = 2'd0; mm1_tag = 7'd0;
        mm2_v = 1'b0; mm2_mode = 2'd0; mm2_sa = idx[3:2]; mm2_sb = idx[1:0]; mm2_tag = 7'd0;
        a1_v  = 1'b0; a2_v = 1'b0; a3_v = 1'b0; d_start = 1'b0;

        case (state)
        ST_S1: begin
            // mm1: x̂⁻ = A·x̂ (4 lượt) ; mm2: A·P (16 lượt)
            if (idx < 5'd4) begin
                mm1_v = 1'b1; mm1_tag = {D_XP, 2'b00, idx[1:0]};
            end
            if (idx < 5'd16) begin
                mm2_v = 1'b1; mm2_tag = {D_AP, idx[3:0]};
            end
        end
        ST_S2: begin
            // mm2: (AP)·Aᵀ (16 lượt)
            if (idx < 5'd16) begin
                mm2_v = 1'b1; mm2_tag = {D_APAT, idx[3:0]};
            end
        end
        ST_S2A: begin
            // add1: P⁻ = APAᵀ + Q
            a1_v = (idx == 5'd0);
        end
        ST_S3A: begin
            // add1: S = HP⁻Hᵀ + R ; add2: e = z − Hx̂⁻
            a1_v = (idx == 5'd0);
            a2_v = (idx == 5'd0);
        end
        ST_S4: begin
            // div0/1: 1/S00, 1/S11 ; mm1: ex², ey² (2 lượt)
            d_start = (idx == 5'd0);
            if (idx < 5'd2) begin
                mm1_v = 1'b1; mm1_sb = idx[1:0]; mm1_tag = {D_ESQ, 2'b00, idx[1:0]};
            end
        end
        ST_S5: begin
            // mm2 chế độ 1: K = P⁻Hᵀ·S⁻¹ (4 lượt) ; mm1: d² = ex²·Si0 + ey²·Si1 (1 lượt)
            if (idx < 5'd4) begin
                mm2_v = 1'b1; mm2_mode = 2'd1; mm2_sa = idx[1:0];
                mm2_tag = {D_K, 2'b00, idx[1:0]};
            end
            if (idx == 5'd0) begin
                mm1_v = 1'b1; mm1_tag = {D_D2, 4'd0};
            end
        end
        ST_S6: begin
            // mm1 chế độ 2: K·e (2 lượt) ; mm2: (KH)·P⁻ (16 lượt)
            if (idx < 5'd2) begin
                mm1_v = 1'b1; mm1_mode = 2'd2; mm1_sa = {idx[0], 1'b0};
                mm1_tag = {D_KE, 2'b00, idx[0], 1'b0};
            end
            if (idx < 5'd16) begin
                mm2_v = 1'b1; mm2_tag = {D_KHP, idx[3:0]};
            end
            // add3: x̂ = x̂⁻ + K·e (khi mm1 xong)
            a3_v = (xph == 2'd0) && (idx >= 5'd2) && (infl1 == 5'd0);
            // add1: P = P⁻ − (KH)P⁻ (khi mm2 xong)
            a1_v = (pph == 2'd0) && (idx >= 5'd16) && (infl2 == 5'd0);
        end
        default: ;
        endcase
    end

    // ------------------------------------------------------------------
    // Các khối tính toán dùng chung
    // ------------------------------------------------------------------
    mat_mul #(.TAGW(7)) u_mm1 (
        .clk(clk), .rst_n(rst_n), .in_valid(mm1_v), .mode(mm1_mode),
        .sel_a(mm1_sa), .sel_b(mm1_sb), .A(mm1_A), .B(mm1_B), .in_tag(mm1_tag),
        .out_valid(mm1_ov), .c0(mm1_c0), .c1(mm1_c1), .out_tag(mm1_ot)
    );
    mat_mul #(.TAGW(7)) u_mm2 (
        .clk(clk), .rst_n(rst_n), .in_valid(mm2_v), .mode(mm2_mode),
        .sel_a(mm2_sa), .sel_b(mm2_sb), .A(mm2_A), .B(mm2_B), .in_tag(mm2_tag),
        .out_valid(mm2_ov), .c0(mm2_c0), .c1(mm2_c1), .out_tag(mm2_ot)
    );

    mat_add #(.N(16)) u_add1 (
        .clk(clk), .rst_n(rst_n), .in_valid(a1_v), .sub(a1_sub_r),
        .a(a1_a), .b(a1_b), .y(a1_y), .out_valid(a1_ov)
    );
    // add2 luôn tính e = z - Hx̂⁻ (làn 0 = zx - xp[0], làn 1 = zy - xp[2])
    mat_add #(.N(4)) u_add2 (
        .clk(clk), .rst_n(rst_n), .in_valid(a2_v), .sub(1'b1),
        .a({ZERO, ZERO, zy, zx}), .b({ZERO, ZERO, xp[2], xp[0]}),
        .y(a2_y), .out_valid(a2_ov)
    );
    // add3 luôn tính x̂ = x̂⁻ + K·e
    mat_add #(.N(4)) u_add3 (
        .clk(clk), .rst_n(rst_n), .in_valid(a3_v), .sub(1'b0),
        .a(xp_v), .b(Ke_v), .y(a3_y), .out_valid(a3_ov)
    );

    // S⁻¹ = diag(1/S00, 1/S11)
    fp32_div u_div0 (.clk(clk), .rst_n(rst_n), .start(d_start), .a(ONE), .b(Sm[0]),
                     .done(d0_done), .y(d0_y));
    fp32_div u_div1 (.clk(clk), .rst_n(rst_n), .start(d_start), .a(ONE), .b(Sm[3]),
                     .done(d1_done), .y(d1_y));

    // ------------------------------------------------------------------
    // FSM + ghi kết quả
    // ------------------------------------------------------------------
    integer k;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= ST_IDLE; idx <= 0; infl1 <= 0; infl2 <= 0;
            done <= 1'b0; step <= 3'd0; cycles <= 16'd0; cnt <= 16'd0;
            mv <= 1'b1; d0_ok <= 1'b0; d1_ok <= 1'b0;
            xph <= 2'd0; pph <= 2'd0;
            trk <= 1'b0; rej_cnt <= 16'd0; gated <= 1'b0; gated_r <= 1'b0;
            mm1_sel <= MM1_AX; mm2_sel <= MM2_AP; a1_sel <= A1_Q; a1_sub_r <= 1'b0;
            zx <= ZERO; zy <= ZERO; Si0 <= ZERO; Si1 <= ZERO;
            e_r[0] <= ZERO; e_r[1] <= ZERO; ex2 <= ZERO; ey2 <= ZERO; d2 <= ZERO;
            for (k = 0; k < 4; k = k + 1)  xh[k] <= ZERO;
            for (k = 0; k < 16; k = k + 1) P[k]  <= (k == 0 || k == 10) ? R_DIAG :
                                                    (k == 5 || k == 15) ? PV0    : ZERO;
        end else begin
            done <= 1'b0;

            infl1 <= infl1 + (mm1_v ? 5'd1 : 5'd0) - (mm1_ov ? 5'd1 : 5'd0);
            infl2 <= infl2 + (mm2_v ? 5'd1 : 5'd0) - (mm2_ov ? 5'd1 : 5'd0);

            // ---- ghi kết quả mm1 theo tag ----
            if (mm1_ov) begin
                case (mm1_ot[6:4])
                D_XP:  xp[mm1_ot[1:0]] <= mm1_c0;
                D_ESQ: if (mm1_ot[0]) ey2 <= mm1_c0; else ex2 <= mm1_c0;
                D_D2:  d2 <= mm1_c0;
                D_KE:  begin Ke[mm1_ot[1:0]] <= mm1_c0; Ke[mm1_ot[1:0] + 2'd1] <= mm1_c1; end
                default: ;
                endcase
            end
            // ---- ghi kết quả mm2 theo tag ----
            if (mm2_ov) begin
                case (mm2_ot[6:4])
                D_AP:   AP[mm2_ot[3:0]]   <= mm2_c0;
                D_APAT: APAt[mm2_ot[3:0]] <= mm2_c0;
                D_K:    begin K[{mm2_ot[1:0], 1'b0}] <= mm2_c0; K[{mm2_ot[1:0], 1'b1}] <= mm2_c1; end
                D_KHP:  KHP[mm2_ot[3:0]]  <= mm2_c0;
                default: ;
                endcase
            end

            if (state != ST_IDLE) cnt <= cnt + 16'd1;

            case (state)
            ST_IDLE: begin
                step <= 3'd0;
                if (start) begin
                    zx <= z_x; zy <= z_y; mv <= sample_valid;
                    idx <= 0; cnt <= 16'd1; gated_r <= 1'b0;
                    if (!trk) begin
                        // Mẫu đầu tiên: khởi tạo track từ phép đo hợp lệ, không predict
                        if (sample_valid) begin
                            xh[0] <= z_x; xh[1] <= ZERO; xh[2] <= z_y; xh[3] <= ZERO;
                            for (k = 0; k < 16; k = k + 1)
                                P[k] <= (k == 0 || k == 10) ? R_DIAG :
                                        (k == 5 || k == 15) ? PV0    : ZERO;
                            trk     <= 1'b1;
                            rej_cnt <= 16'd0;
                        end
                        step  <= 3'd1;
                        state <= ST_DONE;
                    end else begin
                        mm1_sel <= MM1_AX; mm2_sel <= MM2_AP;
                        step    <= 3'd1;
                        state   <= ST_S1;
                    end
                end
            end
            ST_S1: begin
                if (idx < 5'd16) idx <= idx + 5'd1;
                else if (mm_idle) begin
                    idx <= 0; mm2_sel <= MM2_APAT; step <= 3'd2; state <= ST_S2;
                end
            end
            ST_S2: begin
                if (idx < 5'd16) idx <= idx + 5'd1;
                else if (mm_idle) begin
                    idx <= 0; a1_sel <= A1_Q; a1_sub_r <= 1'b0; state <= ST_S2A;
                end
            end
            ST_S2A: begin
                if (idx == 5'd0) idx <= 5'd1;
                if (a1_ov) begin
                    for (k = 0; k < 16; k = k + 1) Pp[k] <= a1_y[32*k +: 32];
                    idx <= 0;
                    if (mv) begin
                        a1_sel <= A1_S; a1_sub_r <= 1'b0; step <= 3'd3; state <= ST_S3A;
                    end else begin
                        // mất mẫu đo: chỉ dự đoán
                        for (k = 0; k < 4; k = k + 1)  xh[k] <= xp[k];
                        for (k = 0; k < 16; k = k + 1) P[k]  <= a1_y[32*k +: 32];
                        gated_r <= 1'b0;
                        state   <= ST_DONE;
                    end
                end
            end
            ST_S3A: begin
                if (idx == 5'd0) idx <= 5'd1;
                if (a1_ov) begin
                    for (k = 0; k < 4; k = k + 1) Sm[k] <= a1_y[32*k +: 32];
                    e_r[0] <= a2_y[31:0];
                    e_r[1] <= a2_y[63:32];
                    idx <= 0; d0_ok <= 1'b0; d1_ok <= 1'b0;
                    mm1_sel <= MM1_ESQ; step <= 3'd4; state <= ST_S4;
                end
            end
            ST_S4: begin
                if (idx < 5'd2) idx <= idx + 5'd1;
                if (d0_done) begin Si0 <= d0_y; d0_ok <= 1'b1; end
                if (d1_done) begin Si1 <= d1_y; d1_ok <= 1'b1; end
                if ((d0_ok || d0_done) && (d1_ok || d1_done) && (idx >= 5'd2) && mm_idle) begin
                    idx <= 0; mm1_sel <= MM1_D2; mm2_sel <= MM2_K;
                    step <= 3'd5; state <= ST_S5;
                end
            end
            ST_S5: begin
                if (idx < 5'd4) idx <= idx + 5'd1;
                else if (mm_idle) begin
                    idx <= 0;
                    if (do_gate || d2_invalid) begin
                        // d² không hữu hạn: bỏ cập nhật để bảo vệ trạng thái,
                        // kể cả khi tắt gate hoặc đã dùng hết ngân sách loại mẫu.
                        for (k = 0; k < 4; k = k + 1)  xh[k] <= xp[k];
                        for (k = 0; k < 16; k = k + 1) P[k]  <= Pp[k];
                        // Chỉ tăng khi dưới giới hạn unsigned, nên đếm bão hòa
                        // tại REJ_LIMIT (tối đa 65535) trước lần cập nhật kế tiếp.
                        if (do_gate) rej_cnt <= rej_cnt + 16'd1;
                        gated_r <= 1'b1;
                        state   <= ST_DONE;
                    end else begin
                        rej_cnt <= 16'd0;
                        gated_r <= 1'b0;
                        xph <= 2'd0; pph <= 2'd0;
                        mm1_sel <= MM1_KE; mm2_sel <= MM2_KHP;
                        a1_sel <= A1_UPD; a1_sub_r <= 1'b1;
                        step <= 3'd6; state <= ST_S6;
                    end
                end
            end
            ST_S6: begin
                if (idx < 5'd16) idx <= idx + 5'd1;
                if (a3_v)  xph <= 2'd1;
                if (a3_ov) begin
                    for (k = 0; k < 4; k = k + 1) xh[k] <= a3_y[32*k +: 32];
                    xph <= 2'd2;
                end
                if (a1_v)  pph <= 2'd1;
                if (a1_ov) begin
                    for (k = 0; k < 16; k = k + 1) P[k] <= a1_y[32*k +: 32];
                    pph <= 2'd2;
                end
                if (xph == 2'd2 && pph == 2'd2) state <= ST_DONE;
            end
            ST_DONE: begin
                done   <= 1'b1;
                cycles <= cnt + 16'd1;
                gated  <= gated_r;
                step   <= 3'd0;
                state  <= ST_IDLE;
            end
            default: state <= ST_IDLE;
            endcase
        end
    end

    assign busy   = (state != ST_IDLE);
    assign x_est  = xh[0];
    assign vx_est = xh[1];
    assign y_est  = xh[2];
    assign vy_est = xh[3];
endmodule
