// ============================================================================
// tb_kalman_core.v — Testbench lõi Kalman (không qua UART)
//   +MEAS=<file>  : tọa độ đo, mỗi dòng "X Y" hex FP32 (NaN = mất mẫu)
//   +OUT=<file>   : ghi kết quả phần cứng, mỗi dòng "x vx y vy cycles gated"
//   +N=<số mẫu>
//   Mỗi mẫu: đưa z_k, phát xung start, chờ done, ghi x̂_k và số chu kỳ.
// ============================================================================
`timescale 1ns/1ps
module tb_kalman_core;
    localparam MAXN = 4096;

    reg clk = 1'b0;
    always #10 clk = ~clk;                       // 50 MHz -> T_clk = 20 ns

    reg         rst_n = 1'b0;
    reg         start = 1'b0, meas_valid = 1'b1;
    reg  [31:0] z_x = 0, z_y = 0;
    wire        done, busy, gated, trk;
    wire [31:0] x_est, vx_est, y_est, vy_est;
    wire [2:0]  step;
    wire [15:0] cycles;

    kalman_core dut (
        .clk(clk), .rst_n(rst_n), .start(start), .meas_valid(meas_valid),
        .z_x(z_x), .z_y(z_y), .done(done), .busy(busy),
        .x_est(x_est), .vx_est(vx_est), .y_est(y_est), .vy_est(vy_est),
        .step(step), .cycles(cycles), .gated(gated), .trk(trk)
    );

    reg  [31:0] mem [0:2*MAXN-1];
    reg  [8*256-1:0] f_meas, f_out;
    integer n, k, fo, t0, ncyc, cmin, cmax, csum, ngated;

    function is_nan;
        input [31:0] v;
        is_nan = (v[30:23] == 8'hFF) && (v[22:0] != 0);
    endfunction

    // đếm số chu kỳ mỗi bước (để báo cáo lịch 7 bước)
    integer step_cnt [0:7];
    integer s;
    always @(posedge clk) if (busy) step_cnt[step] = step_cnt[step] + 1;

    initial begin
        if (!$value$plusargs("MEAS=%s", f_meas)) f_meas = "tb/vectors/tc02_cv_meas.hex";
        if (!$value$plusargs("OUT=%s",  f_out))  f_out  = "tb/vectors/tc02_cv_hw.txt";
        if (!$value$plusargs("N=%d",    n))      n      = 60;
        $readmemh(f_meas, mem, 0, 2*n-1);
        fo = $fopen(f_out, "w");
        cmin = 1 << 30; cmax = 0; csum = 0; ngated = 0;
        for (s = 0; s < 8; s = s + 1) step_cnt[s] = 0;

        repeat (5) @(negedge clk);
        rst_n = 1'b1;
        repeat (5) @(negedge clk);

        for (k = 0; k < n; k = k + 1) begin
            z_x = mem[2*k]; z_y = mem[2*k+1];
            meas_valid = !is_nan(z_x);
            start = 1'b1; t0 = $time;
            @(negedge clk);
            start = 1'b0;
            while (!done) @(negedge clk);
            ncyc = ($time - t0) / 20;            // số chu kỳ từ start đến done
            if (ncyc < cmin) cmin = ncyc;
            if (ncyc > cmax) cmax = ncyc;
            csum = csum + ncyc;
            if (gated) ngated = ngated + 1;
            $fwrite(fo, "%h %h %h %h %0d %0d\n", x_est, vx_est, y_est, vy_est, ncyc, gated);
            repeat (3) @(negedge clk);
        end
        $fclose(fo);
        $display("%0d mẫu | chu kỳ/mẫu: min %0d, max %0d, TB %0d | gated=%0d | thanh ghi cycles = %0d",
                 n, cmin, cmax, csum / n, ngated, cycles);
        $display("Chu kỳ theo bước (cộng dồn / số mẫu):");
        for (s = 1; s < 7; s = s + 1)
            $display("  bước %0d: %0d", s, step_cnt[s] / n);
        $finish;
    end

    initial begin
        #50_000_000;                              // chống treo
        $display("TIMEOUT"); $finish;
    end
endmodule
