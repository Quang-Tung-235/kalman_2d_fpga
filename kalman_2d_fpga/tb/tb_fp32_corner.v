`timescale 1ns/1ps

module tb_fp32_corner;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst_n = 0, start = 0, sub = 0;
    reg [31:0] a = 0, b = 0;
    wire [31:0] sum, product, quotient;
    wire done;

    fp32_add add_unit(clk, a, b, sub, sum);
    fp32_mul mul_unit(clk, a, b, product);
    fp32_div div_unit(clk, rst_n, start, a, b, done, quotient);

    reg [2047:0] path;
    reg [255:0] category;
    reg [23:0] operation;
    reg [31:0] ieee, expected, actual;
    integer fd, op, fields, ticks, count, failures;

    initial begin
        count = 0;
        failures = 0;
        if (!$value$plusargs("FPVEC=%s", path)) $fatal(1, "FAIL missing +FPVEC");
        fd = $fopen(path, "r");
        if (!fd) $fatal(1, "FAIL cannot open %0s", path);
        repeat (2) @(negedge clk);
        rst_n = 1;
        fields = $fscanf(fd, "%s %s %d %h %h %h %h", category, operation, op, a, b, ieee, expected);
        while (fields == 7) begin
            ticks = 0;
            sub = (op == 1);
            start = (op == 3);
            @(negedge clk);
            start = 0;
            ticks = 1;
            case (op)
                0, 1: begin repeat (2) @(negedge clk); actual = sum; end
                2: begin @(negedge clk); actual = product; end
                3: begin
                    while (done !== 1'b1 && ticks < 30) begin
                        @(negedge clk);
                        ticks = ticks + 1;
                    end
                    if (done !== 1'b1) $fatal(1, "FAIL divider timeout at vector %0d", count);
                    actual = quotient;
                end
                default: $fatal(1, "FAIL invalid operation %0d", op);
            endcase
            $display("FP %0s %0s %08h %08h %08h %08h %08h", category, operation, a, b, ieee, expected, actual);
            if (actual !== expected) begin
                $display("FAIL %0s %0s %08h %08h expected %08h actual %08h",
                         category, operation, a, b, expected, actual);
                failures = failures + 1;
            end
            count = count + 1;
            fields = $fscanf(fd, "%s %s %d %h %h %h %h", category, operation, op, a, b, ieee, expected);
        end
        if (!$feof(fd) || fields > 0 || count == 0)
            $fatal(1, "FAIL malformed or empty vector file");
        $fclose(fd);
        $display("FP summary count=%0d FTZ_oracle_mismatches=%0d", count, failures);
        if (failures) $fatal(1, "FAIL FP32 FTZ comparison");
        $finish;
    end
endmodule
