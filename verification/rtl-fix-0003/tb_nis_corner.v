`timescale 1ns/1ps

module tb_nis_corner;
    localparam [31:0] ZERO = 32'h00000000, ONE = 32'h3f800000;
    localparam [31:0] FAR = 32'h447a0000, HUGE = 32'h60ad78ec;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg singular_start = 0, upper_start = 0, valid = 1;
    reg [31:0] zx = ZERO;
    wire singular_done, singular_gated, upper_done, upper_gated, upper_tracked;
    wire [31:0] singular_x, singular_vx, singular_y, singular_vy;
    wire [31:0] upper_x;
    wire [15:0] upper_cycles;
    integer i;

    // Zero innovation covariance produces Inf reciprocals and a natural
    // NaN from the zero component of a finite measurement's squared residual.
    kalman_core #(.R_DIAG(ZERO), .Q_PP(ZERO), .Q_PV(ZERO), .Q_VV(ZERO),
                  .PV0(ZERO), .GATE(ZERO), .MAX_REJ(0)) singular_dut (
        .clk(clk), .rst_n(rst_n), .start(singular_start), .meas_valid(1'b1),
        .z_x(zx), .z_y(ZERO), .done(singular_done), .gated(singular_gated),
        .x_est(singular_x), .vx_est(singular_vx), .y_est(singular_y), .vy_est(singular_vy)
    );
    kalman_core #(.MAX_REJ(65535)) upper_dut (
        .clk(clk), .rst_n(rst_n), .start(upper_start), .meas_valid(valid),
        .z_x(zx), .z_y(ZERO), .done(upper_done), .gated(upper_gated), .trk(upper_tracked),
        .x_est(upper_x), .cycles(upper_cycles)
    );

    task send;
        input singular;
        input [31:0] x;
        input mv;
        integer ticks;
        begin
            zx = x;
            valid = mv;
            singular_start = singular;
            upper_start = !singular;
            @(negedge clk);
            singular_start = 0;
            upper_start = 0;
            ticks = 0;
            while ((singular ? singular_done : upper_done) !== 1'b1 && ticks < 200) begin
                @(negedge clk);
                ticks = ticks + 1;
            end
            if (ticks == 200) $fatal(1, "FAIL NIS corner timeout");
        end
    endtask

    initial begin
        repeat (3) @(negedge clk);
        rst_n = 1;

        send(1, ZERO, 1);
        send(1, ONE, 1);
        if (singular_dut.d2[30:23] !== 8'hff || singular_dut.d2[22:0] === 23'd0 ||
            singular_dut.mv !== 1'b1 || singular_gated !== 1'b1 ||
            singular_dut.rej_cnt !== 16'd0 ||
            {singular_x, singular_vx, singular_y, singular_vy} !== 128'd0)
            $fatal(1, "FAIL finite measurement with NaN NIS and gate disabled");
        for (i = 0; i < 16; i = i + 1)
            if (singular_dut.P[i] !== ZERO) $fatal(1, "FAIL NaN NIS changed predicted covariance");
        $display("PASS finite pair yields NaN NIS=%08h with gate disabled, gated=1 rej_cnt=0",
                 singular_dut.d2);

        send(0, ONE, 0);
        if (upper_tracked !== 1'b0 || upper_cycles !== 16'd2 || upper_x !== ZERO)
            $fatal(1, "FAIL finite data with meas_valid=0 initialized track");
        send(0, ZERO, 1);

        // Seed the count just below the upper boundary without running 65,534 iterations.
        upper_dut.rej_cnt = 16'hfffe;
        send(0, FAR, 1);
        if (upper_gated !== 1'b1 || upper_dut.rej_cnt !== 16'hffff || upper_cycles !== 16'd102)
            $fatal(1, "FAIL did not saturate at 65535");
        send(0, ONE, 0);
        if (upper_gated !== 1'b0 || upper_dut.rej_cnt !== 16'hffff || upper_cycles !== 16'd56)
            $fatal(1, "FAIL missing sample changed saturated counter");
        send(0, HUGE, 1);
        if (upper_gated !== 1'b1 || upper_dut.rej_cnt !== 16'hffff ||
            upper_dut.d2 !== 32'h7f800000 || upper_cycles !== 16'd102)
            $fatal(1, "FAIL infinite NIS changed saturated counter");
        send(0, FAR, 1);
        if (upper_gated !== 1'b0 || upper_dut.rej_cnt !== 16'd0 ||
            upper_cycles !== 16'd131 || upper_x === ZERO)
            $fatal(1, "FAIL finite sample did not update after 65535 rejections");
        $display("PASS MAX_REJ=65535 reaches limit, missing/Inf NIS preserve it, finite sample updates");
        $finish;
    end
endmodule
