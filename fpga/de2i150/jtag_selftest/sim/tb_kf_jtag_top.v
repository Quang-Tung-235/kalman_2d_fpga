`timescale 1ns/1ps
// ============================================================================
// tb_kf_jtag_top.v — Mô phỏng kf_jtag_top (JTAG thay bằng stub)
//   1) Nhấn KEY1 -> tự kiểm tra 400 mẫu từ ROM, in thống kê, kiểm tra HEX hiện "400P 131"
//   2) Chế độ PC: gửi lại 60 mẫu tc02 qua "source" như Tcl làm, so với ROM kỳ vọng
//   Chạy trong thư mục fpga/de2i150/jtag_selftest (để $readmemh tìm thấy rom_*.hex)
// ============================================================================
module tb_kf_jtag_top #(
    parameter ROM_MEAS = "rom_meas.hex",
    parameter ROM_EXP  = "rom_exp.hex"
);
    reg clk = 0;
    always #10 clk = ~clk;
    reg  [3:0]  KEY = 4'hF;
    reg  [17:0] SW  = 0;
    wire [17:0] LEDR;
    wire [8:0]  LEDG;
    wire [6:0]  HEX0, HEX1, HEX2, HEX3, HEX4, HEX5, HEX6, HEX7;

    kf_jtag_top #(.ROM_MEAS(ROM_MEAS), .ROM_EXP(ROM_EXP)) dut (
        .CLOCK_50(clk), .KEY(KEY), .SW(SW), .LEDR(LEDR), .LEDG(LEDG),
        .HEX0(HEX0), .HEX1(HEX1), .HEX2(HEX2), .HEX3(HEX3),
        .HEX4(HEX4), .HEX5(HEX5), .HEX6(HEX6), .HEX7(HEX7));

    function [7:0] ch;   // 7 đoạn (mức thấp) -> ký tự
        input [6:0] s;
        case (~s)
        7'h3F: ch = "0"; 7'h06: ch = "1"; 7'h5B: ch = "2"; 7'h4F: ch = "3"; 7'h66: ch = "4";
        7'h6D: ch = "5"; 7'h7D: ch = "6"; 7'h07: ch = "7"; 7'h7F: ch = "8"; 7'h6F: ch = "9";
        7'h71: ch = "F"; 7'h73: ch = "P"; 7'h40: ch = "-"; 7'h00: ch = " "; default: ch = "?";
        endcase
    endfunction

    reg [83:0]  meas [0:511];
    reg [127:0] expv [0:511];
    integer k, bad, dc, t;
    reg tog;
    initial begin
        $readmemh(ROM_MEAS, meas);
        $readmemh(ROM_EXP,  expv);
        KEY[0] = 0; repeat (5) @(posedge clk); KEY[0] = 1;
        repeat (30) @(posedge clk);

        // ---- 1) tự kiểm tra ----
        KEY[1] = 0; repeat (10) @(posedge clk); KEY[1] = 1;
        wait (dut.st_have);
        repeat (3) @(posedge clk);
        $display("SELFTEST: n_done=%0d n_match=%0d n_latok=%0d lat_min=%0d lat_max=%0d first_bad=%h total_clk=%0d pass=%b",
                 dut.n_done, dut.n_match, dut.n_latok, dut.lat_min, dut.lat_max, dut.first_bad,
                 dut.total_clk, dut.st_pass);
        $display("HEX: [%s%s%s%s%s%s%s%s]  LEDG=%b", ch(HEX7), ch(HEX6), ch(HEX5), ch(HEX4),
                 ch(HEX3), ch(HEX2), ch(HEX1), ch(HEX0), LEDG);

        // ---- 2) chế độ PC (giống kf_host.tcl), tc02 = 60 mẫu đầu ----
        dut.u_kfct.src = 4'h2;  #1000;                // soft reset
        dut.u_kfin.src = 68'd0; tog = 0; #1000;
        dut.u_kfct.src = 4'h0;  #1000;
        bad = 0;
        for (k = 0; k < 60; k = k + 1) begin
            dc = dut.done_cnt;
            tog = ~tog;
            dut.u_kfin.src = {3'b0, tog, meas[k][63:32], meas[k][31:0]};
            t = 0;
            while (dut.done_cnt == dc && t < 1000) begin @(posedge clk); t = t + 1; end
            #200;
            if (dut.ou_prb !== expv[k] || dut.lat !== meas[k][79:64]) begin
                bad = bad + 1;
                $display("  mau %0d SAI: hw=%h exp=%h lat=%0d sim=%0d", k, dut.ou_prb, expv[k], dut.lat, meas[k][79:64]);
            end
        end
        $display("HOST: 60 mau tc02, sai %0d, lat cuoi = %0d, cycles core = %0d, magic=%h",
                 bad, dut.lat, dut.kf_cycles, dut.in_prb[63:56]);
        $finish;
    end
    initial begin #20_000_000; $display("TIMEOUT"); $finish; end
endmodule
