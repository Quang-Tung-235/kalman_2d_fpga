`timescale 1ns/1ps
// ============================================================================
// kf_jtag_top.v — BÀI TEST 2: lõi Kalman (RTL gốc, KHÔNG sửa) chạy trên chip,
//                 giao tiếp PC qua USB-Blaster (JTAG) thay cho USB-UART.
//
//   Chế độ A — PC điều khiển từng mẫu (giống board_run.py nhưng qua JTAG):
//     PC ghi z_x, z_y + đảo bit start  ->  lõi chạy 1 lần lọc  ->  PC đọc x̂, vx, ŷ, vy
//     và số chu kỳ clock đo bằng phần cứng (start -> done, cùng định nghĩa với testbench).
//
//   Chế độ B — tự kiểm tra trên chip (KEY1 hoặc lệnh JTAG):
//     400 mẫu đo + 400 kết quả kỳ vọng (mô hình FP32 Python) nằm sẵn trong ROM.
//     FSM chạy liên tục 5 kịch bản ở 50 MHz, so từng bit, đếm mẫu khớp,
//     so số chu kỳ từng mẫu với mô phỏng ModelSim. Kết quả hiện ngay trên HEX/LED.
//
//   Hiển thị (SW0 = 0):  HEX7-5 = số mẫu khớp bit (vd "400"),  HEX4 = P (đạt) / F (lỗi)
//                        HEX3-0 = số chu kỳ của lần lọc gần nhất (vd "152")
//                (SW0 = 1): HEX7-0 = tổng số clock của cả lần tự kiểm tra (hex)
//                (SW1 = 1): HEX7-0 = số lần lọc đã chạy (hex)
//   LEDR[15:0] = số lần lọc,  LEDR[16] = lõi bận,  LEDR[17] = nhịp tim
//   LEDG[0] = đang tự kiểm tra,  LEDG[1] = ĐẠT,  LEDG[2] = LỖI
//   KEY0 = reset toàn bộ,  KEY1 = chạy tự kiểm tra
//
//   JTAG (In-System Sources & Probes):
//     "KFIN" source[67:0] = {3'b0, start_tog, z_y, z_x}   probe[63:0]  = trạng thái
//     "KFCT" source[3:0]  = {2'b0, soft_rst, st_go}       probe[127:0] = thống kê tự kiểm tra
//     "KFOU" source[3:0]  = (không dùng)                   probe[127:0] = {vy, y, vx, x}
// ============================================================================
module kf_jtag_top #(
    parameter ROM_MEAS = "rom_meas.hex",
    parameter ROM_EXP  = "rom_exp.hex"
)(
    input  wire        CLOCK_50,
    input  wire [3:0]  KEY,
    input  wire [17:0] SW,
    output wire [17:0] LEDR,
    output wire [8:0]  LEDG,
    output wire [6:0]  HEX0, HEX1, HEX2, HEX3, HEX4, HEX5, HEX6, HEX7
);
    wire clk = CLOCK_50;

    // ---------------- reset toàn cục: KEY0 -> đồng bộ 2 FF ----------------
    reg [1:0] rst_sync;
    always @(posedge clk or negedge KEY[0])
        if (!KEY[0]) rst_sync <= 2'b00;
        else         rst_sync <= {rst_sync[0], 1'b1};
    wire rst_n = rst_sync[1];

    // ---------------- JTAG ISSP ----------------
    wire [67:0]  in_src;
    wire [63:0]  in_prb;
    wire [3:0]   ct_src;
    wire [127:0] ct_prb;
    wire [3:0]   ou_src;
    wire [127:0] ou_prb;

    altsource_probe #(
        .sld_auto_instance_index("YES"), .sld_instance_index(0), .instance_id("KFIN"),
        .probe_width(64), .source_width(68), .source_initial_value("0"),
        .enable_metastability("NO")
    ) u_kfin (.probe(in_prb), .source(in_src));

    altsource_probe #(
        .sld_auto_instance_index("YES"), .sld_instance_index(1), .instance_id("KFCT"),
        .probe_width(128), .source_width(4), .source_initial_value("0"),
        .enable_metastability("NO")
    ) u_kfct (.probe(ct_prb), .source(ct_src));

    altsource_probe #(
        .sld_auto_instance_index("YES"), .sld_instance_index(2), .instance_id("KFOU"),
        .probe_width(128), .source_width(4), .source_initial_value("0"),
        .enable_metastability("NO")
    ) u_kfou (.probe(ou_prb), .source(ou_src));

    // ---------------- đồng bộ tín hiệu điều khiển từ JTAG / nút nhấn ----------------
    reg [2:0] tog_s, go_s, key1_s;
    reg [1:0] srst_s;
    reg [3:0] arm;                                   // chặn cạnh giả ngay sau reset
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tog_s <= 0; go_s <= 0; key1_s <= 3'b111; srst_s <= 0; arm <= 0;
        end else begin
            tog_s  <= {tog_s[1:0],  in_src[64]};
            go_s   <= {go_s[1:0],   ct_src[0]};
            key1_s <= {key1_s[1:0], KEY[1]};
            srst_s <= {srst_s[0],   ct_src[1]};
            if (arm != 4'hF) arm <= arm + 4'd1;
        end
    end
    wire armed       = (arm == 4'hF);
    wire host_ev     = armed & (tog_s[2] ^ tog_s[1]);     // PC đảo bit start
    wire go_ev       = armed & ((go_s[1] & ~go_s[2]) |    // PC: cạnh lên st_go
                                (~key1_s[1] & key1_s[2])); // KEY1 vừa nhấn

    // ---------------- ROM tự kiểm tra (do host/jtag/gen_rom.py tạo) ----------------
    //   rom_meas: [31:0] z_x, [63:32] z_y, [79:64] số chu kỳ mô phỏng,
    //             [80] reset trước mẫu (đầu kịch bản), [81] mẫu cuối
    //   rom_exp : {vy, y, vx, x} kỳ vọng (mô hình FP32)
    reg [83:0]  rom_meas [0:511];
    reg [127:0] rom_exp  [0:511];
    initial begin
        $readmemh(ROM_MEAS, rom_meas);
        $readmemh(ROM_EXP,  rom_exp);
    end
    reg [8:0]   addr;
    reg [83:0]  m_q;
    reg [127:0] e_q;
    always @(posedge clk) begin
        m_q <= rom_meas[addr];
        e_q <= rom_exp[addr];
    end

    // ---------------- lõi Kalman ----------------
    reg         st_running, st_start, st_rst;
    wire        kf_done, kf_busy, kf_gated, kf_trk;
    wire [31:0] x_est, vx_est, y_est, vy_est;
    wire [2:0]  kf_step;
    wire [15:0] kf_cycles;

    reg core_rst_n;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) core_rst_n <= 1'b0;
        else        core_rst_n <= ~(srst_s[1] | st_rst);

    wire [31:0] kf_zx = st_running ? m_q[31:0]  : in_src[31:0];
    wire [31:0] kf_zy = st_running ? m_q[63:32] : in_src[63:32];
    wire        kf_mv = ~((kf_zx[30:23] == 8'hFF) && (kf_zx[22:0] != 23'd0));  // X = NaN -> mất mẫu
    wire        kf_go = (st_running ? st_start : host_ev) & ~kf_busy;

    kalman_core u_kf (
        .clk(clk), .rst_n(core_rst_n),
        .start(kf_go), .meas_valid(kf_mv), .z_x(kf_zx), .z_y(kf_zy),
        .done(kf_done), .busy(kf_busy),
        .x_est(x_est), .vx_est(vx_est), .y_est(y_est), .vy_est(vy_est),
        .step(kf_step), .cycles(kf_cycles),
        .gated(kf_gated), .trk(kf_trk)
    );

    // ---------------- đo độ trễ bằng phần cứng ----------------
    //   lat = số sườn clock từ sườn lõi nhận start (=1) đến sườn done lên 1
    //   -> trùng định nghĩa ncyc trong tb_kalman_core.v
    reg [15:0] lat;
    reg        lat_run;
    always @(posedge clk or negedge core_rst_n) begin
        if (!core_rst_n) begin lat <= 0; lat_run <= 1'b0; end
        else if (kf_go)  begin lat <= 16'd1; lat_run <= 1'b1; end
        else if (lat_run) begin
            if (kf_done) lat_run <= 1'b0;
            else         lat <= lat + 16'd1;
        end
    end

    reg [15:0] done_cnt;
    always @(posedge clk or negedge rst_n)
        if (!rst_n)       done_cnt <= 0;
        else if (kf_done) done_cnt <= done_cnt + 16'd1;

    // ---------------- FSM tự kiểm tra ----------------
    localparam S_IDLE = 3'd0, S_RD0 = 3'd1, S_RD1 = 3'd2, S_RST = 3'd3,
               S_GO = 3'd4, S_WAIT = 3'd5, S_CMP = 3'd6, S_END = 3'd7;
    reg [2:0]  st;
    reg [3:0]  rcnt;
    reg        st_have;                               // đã chạy xong ít nhất 1 lần
    reg [15:0] n_done, n_match, n_latok, lat_min, lat_max, first_bad;
    reg [31:0] total_clk;

    wire out_eq = ({vy_est, y_est, vx_est, x_est} == e_q);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= S_IDLE; addr <= 0; rcnt <= 0;
            st_running <= 1'b0; st_start <= 1'b0; st_rst <= 1'b0; st_have <= 1'b0;
            n_done <= 0; n_match <= 0; n_latok <= 0; lat_min <= 16'hFFFF; lat_max <= 0;
            first_bad <= 16'hFFFF; total_clk <= 0;
        end else begin
            st_start <= 1'b0;
            if (st_running) total_clk <= total_clk + 32'd1;
            case (st)
            S_IDLE: if (go_ev) begin
                addr <= 0; st_running <= 1'b1; total_clk <= 0;
                n_done <= 0; n_match <= 0; n_latok <= 0; lat_min <= 16'hFFFF; lat_max <= 0;
                first_bad <= 16'hFFFF;
                st <= S_RD0;
            end
            S_RD0: st <= S_RD1;                       // chờ ROM (1 chu kỳ)
            S_RD1: begin
                rcnt <= 0;
                if (m_q[80]) begin st_rst <= 1'b1; st <= S_RST; end   // đầu kịch bản: x̂ = 0, P = 100·I
                else st <= S_GO;
            end
            S_RST: begin
                rcnt <= rcnt + 4'd1;
                if (rcnt == 4'd3) st_rst <= 1'b0;
                if (rcnt == 4'd7) st <= S_GO;
            end
            S_GO: begin st_start <= 1'b1; st <= S_WAIT; end
            S_WAIT: if (kf_done) st <= S_CMP;
            S_CMP: begin
                n_done  <= n_done + 16'd1;
                if (out_eq) n_match <= n_match + 16'd1;
                else if (first_bad == 16'hFFFF) first_bad <= {7'd0, addr};
                if (lat == m_q[79:64]) n_latok <= n_latok + 16'd1;
                if (lat < lat_min) lat_min <= lat;
                if (lat > lat_max) lat_max <= lat;
                if (m_q[81]) st <= S_END;
                else begin addr <= addr + 9'd1; st <= S_RD0; end
            end
            S_END: begin st_running <= 1'b0; st_have <= 1'b1; st <= S_IDLE; end
            default: st <= S_IDLE;
            endcase
        end
    end

    wire st_pass = st_have && (n_done != 0) && (n_match == n_done) && (n_latok == n_done);
    wire st_fail = st_have && !st_pass;

    // ---------------- JTAG probe ----------------
    assign in_prb = {8'hC5, kf_gated, st_pass, st_have, st_running, kf_busy, kf_step,
                     kf_cycles, lat, done_cnt};
    assign ct_prb = {total_clk, first_bad, lat_max, lat_min, n_latok, n_match, n_done};
    assign ou_prb = {vy_est, y_est, vx_est, x_est};

    // ---------------- LED ----------------
    reg [24:0] hb;
    always @(posedge clk) hb <= hb + 25'd1;
    assign LEDR = {hb[24], kf_busy, done_cnt};
    assign LEDG = {4'd0, kf_trk, kf_gated, st_fail, st_pass, st_running};

    // ---------------- HEX ----------------
    wire [19:0] bcd_m, bcd_l;
    bin2bcd16 u_b1 (.bin(n_match), .bcd(bcd_m));
    bin2bcd16 u_b2 (.bin(lat),     .bcd(bcd_l));

    localparam [4:0] BL = 5'd16, DASH = 5'd17, CH_P = 5'd18;
    // bỏ số 0 vô nghĩa ở đầu
    wire       l3z = (bcd_l[15:12] == 0);
    wire       l2z = l3z && (bcd_l[11:8] == 0);
    wire       l1z = l2z && (bcd_l[7:4] == 0);
    wire       m2z = (bcd_m[11:8] == 0);
    wire       m1z = m2z && (bcd_m[7:4] == 0);

    reg [4:0] d7, d6, d5, d4, d3, d2, d1, d0;
    always @* begin
        if (SW[0] || SW[1]) begin
            {d7, d6, d5, d4, d3, d2, d1, d0} = {8{BL}};
            if (SW[0]) begin
                d7 = {1'b0, total_clk[31:28]}; d6 = {1'b0, total_clk[27:24]};
                d5 = {1'b0, total_clk[23:20]}; d4 = {1'b0, total_clk[19:16]};
                d3 = {1'b0, total_clk[15:12]}; d2 = {1'b0, total_clk[11:8]};
                d1 = {1'b0, total_clk[7:4]};   d0 = {1'b0, total_clk[3:0]};
            end else begin
                d7 = BL; d6 = BL; d5 = BL; d4 = BL;
                d3 = {1'b0, done_cnt[15:12]}; d2 = {1'b0, done_cnt[11:8]};
                d1 = {1'b0, done_cnt[7:4]};   d0 = {1'b0, done_cnt[3:0]};
            end
        end else begin
            if (st_have && !st_running) begin
                d7 = m2z ? BL : {1'b0, bcd_m[11:8]};
                d6 = m1z ? BL : {1'b0, bcd_m[7:4]};
                d5 = {1'b0, bcd_m[3:0]};
                d4 = st_pass ? CH_P : 5'd15;           // 'P' = đạt, 'F' = lỗi
            end else begin
                d7 = DASH; d6 = DASH; d5 = DASH; d4 = DASH;
            end
            d3 = l3z ? BL : {1'b0, bcd_l[15:12]};
            d2 = l2z ? BL : {1'b0, bcd_l[11:8]};
            d1 = l1z ? BL : {1'b0, bcd_l[7:4]};
            d0 = {1'b0, bcd_l[3:0]};
        end
    end

    hex7seg h0 (.sym(d0), .seg(HEX0));
    hex7seg h1 (.sym(d1), .seg(HEX1));
    hex7seg h2 (.sym(d2), .seg(HEX2));
    hex7seg h3 (.sym(d3), .seg(HEX3));
    hex7seg h4 (.sym(d4), .seg(HEX4));
    hex7seg h5 (.sym(d5), .seg(HEX5));
    hex7seg h6 (.sym(d6), .seg(HEX6));
    hex7seg h7 (.sym(d7), .seg(HEX7));
endmodule
