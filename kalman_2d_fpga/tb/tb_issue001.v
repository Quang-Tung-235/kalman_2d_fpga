`timescale 1ns/1ps

// Exercise the UART top's parser-to-core connection at the received-byte boundary.
module tb_issue001;
    localparam [31:0] ONE = 32'h3f800000, TWO = 32'h40000000;
    localparam [31:0] QNAN = 32'h7fc12345, PINF = 32'h7f800000, NINF = 32'hff800000;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst_n = 0;
    reg [7:0] rx_data = 0;
    reg rx_valid = 0;
    wire pkt_valid, pkt_err, meas_valid, done, busy, gated, tracked;
    wire [31:0] zx, zy, x, vx, y, vy;
    wire [2:0] step;
    wire [15:0] cycles;
    integer failures = 0;

    packet_parser parser(clk, rst_n, rx_data, rx_valid, pkt_valid, pkt_err, zx, zy, meas_valid);
    kalman_core core(clk, rst_n, pkt_valid & ~busy, meas_valid, zx, zy, done, busy,
                     x, vx, y, vy, step, cycles, gated, tracked);

    function finite;
        input [31:0] word;
        begin finite = word[30:23] != 8'hff; end
    endfunction

    function is_nan;
        input [31:0] word;
        begin is_nan = !finite(word) && (word[22:0] != 23'd0); end
    endfunction

    task send_byte;
        input [7:0] data;
        begin
            rx_data = data;
            rx_valid = 1;
            @(negedge clk);
        end
    endtask

    task sample;
        input [31:0] mx, my;
        input [8*16-1:0] label;
        input integer index;
        reg [63:0] payload;
        reg [7:0] checksum;
        reg was_tracked;
        integer byte_index, ticks;
        begin
            if (busy !== 1'b0) $fatal(1, "FAIL parser driven while core busy");
            was_tracked = tracked;
            payload = {my, mx};
            checksum = 0;
            send_byte(8'haa);
            send_byte(8'h55);
            for (byte_index = 0; byte_index < 8; byte_index = byte_index + 1) begin
                checksum = checksum ^ payload[8*byte_index +: 8];
                send_byte(payload[8*byte_index +: 8]);
            end
            send_byte(checksum);
            rx_valid = 0;
            if (pkt_valid !== 1'b1 || pkt_err !== 1'b0 || zx !== mx || zy !== my)
                $fatal(1, "FAIL packet framing %0s", label);
            $display("INPUT %0s %0d %08h %08h mv=%0d", label, index, mx, my, meas_valid);
            if (meas_valid !== !is_nan(mx)) begin
                $display("FAIL %0s index=%0d parser X-NaN sentinel changed", label, index);
                failures = failures + 1;
            end
            ticks = 0;
            while (done !== 1'b1 && ticks < 200) begin
                @(negedge clk);
                ticks = ticks + 1;
            end
            if (done !== 1'b1) $fatal(1, "FAIL core timeout %0s", label);
            $display("STATE %0s %0d %08h %08h %08h %08h gated=%0d track=%0d cycles=%0d",
                     label, index, x, vx, y, vy, gated, tracked, cycles);
            if (!finite(mx) || !finite(my)) begin
                if (core.mv !== 1'b0 || gated !== 1'b0 || tracked !== was_tracked ||
                    cycles !== (was_tracked ? 16'd56 : 16'd2) ||
                    {x, vx, y, vy} !== (was_tracked ? {ONE, 32'd0, TWO, 32'd0} : 128'd0)) begin
                    $display("FAIL %0s index=%0d invalid pair did not behave as missing", label, index);
                    failures = failures + 1;
                end
            end else if (!was_tracked && (tracked !== 1'b1 || cycles !== 16'd2 ||
                                         {x, vx, y, vy} !== {mx, 32'd0, my, 32'd0})) begin
                $display("FAIL %0s index=%0d first finite pair did not initialize track", label, index);
                failures = failures + 1;
            end
            if ((finite(x) && finite(vx) && finite(y) && finite(vy)) !== 1'b1) begin
                $display("FAIL %0s index=%0d nonfinite state", label, index);
                failures = failures + 1;
            end
        end
    endtask

    task scenario;
        input [8*16-1:0] label;
        input cold;
        input [31:0] mx, my;
        integer index;
        begin
            rst_n = 0;
            repeat (3) @(negedge clk);
            rst_n = 1;
            if (!cold) sample(ONE, TWO, label, 0);
            sample(mx, my, label, 1);
            for (index = 2; index <= 9; index = index + 1)
                sample(TWO, ONE, label, index);
        end
    endtask

    initial begin
        @(negedge clk);
        scenario("x_nan_control", 0, QNAN, ONE);
        scenario("warm_y_nan", 0, ONE, QNAN);
        scenario("warm_x_pinf", 0, PINF, TWO);
        scenario("warm_y_ninf", 0, ONE, NINF);
        scenario("cold_y_nan", 1, ONE, QNAN);
        scenario("cold_x_pinf", 1, PINF, TWO);
        scenario("cold_y_ninf", 1, ONE, NINF);
        $display("ISSUE-001 summary failures=%0d", failures);
        if (failures) $fatal(1, "FAIL measurement validity or finite-state invariant");
        $finish;
    end
endmodule
