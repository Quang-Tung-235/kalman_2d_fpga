`timescale 1ns/1ps

module tb_core_fsm;
    localparam [31:0] ZERO = 32'h00000000, ONE = 32'h3f800000;
    localparam [31:0] FAR = 32'h447a0000, QNAN = 32'h7fc00000, PINF = 32'h7f800000;
    localparam [31:0] HUGE = 32'h60ad78ec; // Finite 1e20, whose squared residual overflows.
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst_n = 0;
    reg start = 0, wrap_start = 0, meas_valid = 1;
    reg [31:0] zx = ZERO, zy = ZERO;
    wire busy, done, gated, tracked;
    wire [31:0] x, vx, y, vy;
    wire [2:0] step;
    wire [15:0] cycles;
    wire wrap_busy, wrap_done, wrap_gated;
    wire [2:0] disabled_done, disabled_gated, disabled_busy;
    wire [95:0] disabled_x;
    reg check_disabled = 0;
    reg previous_done = 0, previous_wrap_done = 0;
    integer done_count = 0, disabled_count = 0, failures = 0;

    kalman_core dut(clk, rst_n, start, meas_valid, zx, zy, done, busy, x, vx, y, vy,
                    step, cycles, gated, tracked);
    kalman_core #(.GATE(32'h358637bd), .MAX_REJ(256)) wrap_dut(
        .clk(clk), .rst_n(rst_n), .start(wrap_start), .meas_valid(1'b1), .z_x(zx), .z_y(zy),
        .done(wrap_done), .busy(wrap_busy), .gated(wrap_gated)
    );

    genvar mode;
    generate for (mode = 0; mode < 3; mode = mode + 1) begin : disabled_gate
        localparam [31:0] GATE_VALUE = mode == 0 ? ZERO : mode == 1 ? PINF : QNAN;
        kalman_core #(.GATE(GATE_VALUE)) core(
            .clk(clk), .rst_n(rst_n), .start(start), .meas_valid(meas_valid), .z_x(zx), .z_y(zy),
            .done(disabled_done[mode]), .busy(disabled_busy[mode]), .gated(disabled_gated[mode]),
            .x_est(disabled_x[32*mode +: 32])
        );
    end endgenerate

    always @(posedge clk) begin
        #1;
        if (!rst_n) begin
            previous_done = 0;
            previous_wrap_done = 0;
        end else begin
            if ((done && (previous_done || busy)) || (wrap_done && (previous_wrap_done || wrap_busy)))
                $fatal(1, "FAIL completion pulse held or asserted while busy");
            if (done) done_count = done_count + 1;
            if (check_disabled && |disabled_done) begin
                if (disabled_done !== 3'b111 || disabled_gated !== 3'b000 || disabled_busy !== 3'b000)
                    $fatal(1, "FAIL GATE=0/+Inf/NaN completion or gating");
                disabled_count = disabled_count + 1;
            end
            previous_done = done;
            previous_wrap_done = wrap_done;
        end
    end

    task pulse;
        input [31:0] mx, my;
        input valid;
        begin
            zx = mx;
            zy = my;
            meas_valid = valid;
            start = 1;
            @(negedge clk);
            start = 0;
        end
    endtask

    task await_done;
        integer ticks;
        begin
            ticks = 0;
            while (done !== 1'b1 && ticks < 200) begin
                @(negedge clk);
                ticks = ticks + 1;
            end
            if (done !== 1'b1) $fatal(1, "FAIL core deadlock state=%0d", dut.state);
        end
    endtask

    task reset_all;
        begin
            #2 rst_n = 0;
            repeat (2) @(negedge clk);
            if (busy !== 1'b0 || done !== 1'b0 || tracked !== 1'b0 ||
                {x, vx, y, vy} !== 128'd0 || dut.infl1 !== 0 || dut.infl2 !== 0)
                $fatal(1, "FAIL reset did not clear core outputs and inflight work");
            rst_n = 1;
        end
    endtask

    task wrap_sample;
        input [31:0] mx;
        integer ticks;
        begin
            zx = mx;
            zy = ZERO;
            wrap_start = 1;
            @(negedge clk);
            wrap_start = 0;
            ticks = 0;
            while (wrap_done !== 1'b1 && ticks < 200) begin
                @(negedge clk);
                ticks = ticks + 1;
            end
            if (wrap_done !== 1'b1) $fatal(1, "FAIL MAX_REJ=256 core timeout");
        end
    endtask

    integer before_count, i;
    initial begin
        @(negedge clk);
        reset_all();
        before_count = done_count;
        pulse(ZERO, ZERO, 1);
        await_done();
        if (tracked !== 1'b1 || {x, vx, y, vy} !== 128'd0)
            $fatal(1, "FAIL initial sample");
        // The next input is presented during the first done cycle, with busy low.
        pulse(ONE, ONE, 1);
        if (busy !== 1'b1 || done !== 1'b0) $fatal(1, "FAIL earliest legal restart");
        repeat (5) @(negedge clk);
        pulse(FAR, FAR, 1); // Busy pulse must be dropped.
        await_done();
        if (gated !== 1'b0 || x[30:23] == 8'hff || x === ZERO ||
            dut.zx !== ONE || dut.zy !== ONE || done_count != before_count + 2)
            $fatal(1, "FAIL busy input overwrote sample or changed completion count");
        repeat (160) @(negedge clk);
        if (busy !== 1'b0 || done !== 1'b0 || done_count != before_count + 2)
            $fatal(1, "FAIL busy input queued or done duplicated");
        $display("PASS earliest legal restart and ignored busy start");

        pulse(ONE, ONE, 1);
        while (step != 3'd4 && busy) @(negedge clk);
        if (step !== 3'd4) $fatal(1, "FAIL divider stage not reached");
        repeat (4) @(negedge clk);
        if (!busy || step !== 3'd4) $fatal(1, "FAIL divide not active before reset");
        before_count = done_count;
        reset_all();
        repeat (160) @(negedge clk);
        if (done_count != before_count) $fatal(1, "FAIL aborted sample completed after reset");
        pulse(ONE, ZERO, 1);
        await_done();
        if (done_count != before_count + 1 || x !== ONE || y !== ZERO || tracked !== 1'b1)
            $fatal(1, "FAIL post-reset fresh start");
        pulse(ONE, ZERO, 1);
        await_done();
        if (done_count != before_count + 2 || x !== ONE || y !== ZERO || gated !== 1'b0)
            $fatal(1, "FAIL post-reset full update");
        $display("PASS reset during active divide, no stale done, fresh init and full update");

        reset_all();
        check_disabled = 1;
        pulse(ZERO, ZERO, 1);
        await_done();
        pulse(FAR, ZERO, 1);
        await_done();
        if (gated !== 1'b1) $fatal(1, "FAIL default finite outlier did not gate");
        repeat (80) @(negedge clk);
        if (disabled_count != 2 || disabled_x[31:0] === ZERO ||
            disabled_x[31:0] !== disabled_x[63:32] || disabled_x[31:0] !== disabled_x[95:64])
            $fatal(1, "FAIL gate-disabled updates");
        check_disabled = 0;
        $display("PASS GATE=0/+Inf/NaN disables gating, finite default threshold gates");

        pulse(ONE, QNAN, 1);
        await_done();
        if (dut.mv !== 1'b0 || dut.rej_cnt !== 16'd1 || gated !== 1'b0 ||
            cycles !== 16'd56 || {x, vx, y, vy} !== 128'd0) begin
            $display("FAIL Y NaN did not follow the missing-measurement path");
            failures = failures + 1;
        end
        $display("Y NaN cycles=%0d gated=%0d rej_cnt=%0d state_y=%08h", cycles, gated, dut.rej_cnt, y);
        repeat (3) @(negedge clk);
        if (done !== 1'b0 || busy !== 1'b0) $fatal(1, "FAIL missing measurement stuck FSM");

        reset_all();
        wrap_sample(ZERO);
        for (i = 1; i <= 257; i = i + 1) begin
            wrap_sample(FAR);
            if (i <= 256 && wrap_gated !== 1'b1)
                $fatal(1, "FAIL premature rejection-limit update sample=%0d", i);
            if (i >= 255)
                $display("wrap sample=%0d gated=%0d rej_cnt=%0d d2=%08h", i, wrap_gated,
                         wrap_dut.rej_cnt, wrap_dut.d2);
            if (i == 256) begin
                if (wrap_dut.rej_cnt !== 16'd256)
                    $fatal(1, "FAIL rejection counter did not reach 256");
                wrap_sample(HUGE);
                $display("finite overflow gated=%0d rej_cnt=%0d d2=%08h cycles=%0d",
                         wrap_gated, wrap_dut.rej_cnt, wrap_dut.d2, wrap_dut.cycles);
                if (wrap_gated !== 1'b1 || wrap_dut.rej_cnt !== 16'd256 ||
                    wrap_dut.d2 !== PINF || wrap_dut.cycles !== 16'd102 ||
                    wrap_dut.x_est !== ZERO || wrap_dut.vx_est !== ZERO)
                    $fatal(1, "FAIL overflow bypassed prediction or changed the exhausted counter");
            end
        end
        if (wrap_gated !== 1'b0) begin
            $display("FAIL MAX_REJ=256 must permit update on sample 257");
            failures = failures + 1;
        end
        $display("FSM summary failures=%0d", failures);
        if (failures) $fatal(1, "FAIL FSM audit");
        $finish;
    end

    initial begin
        #1000000;
        $fatal(1, "FAIL global FSM watchdog");
    end
endmodule
