// ============================================================================
// tb_fp32_units.v — TC-01: kiểm tra từng khối số thực (nhân, cộng, trừ, chia)
//   Đọc fp_vectors.hex (do scripts/gen_fp_vectors.py tạo), so BIT-EXACT với NumPy float32.
//   NaN khớp với mọi NaN. Đường dẫn file: +FPVEC=<file>
// ============================================================================
`timescale 1ns/1ps
module tb_fp32_units;
    reg clk = 1'b0;
    always #10 clk = ~clk;                      // 50 MHz

    reg         rst_n = 1'b0;
    reg  [31:0] a = 0, b = 0;
    reg         sub = 1'b0, dstart = 1'b0;
    wire [31:0] ym, ya, yd;
    wire        ddone;

    fp32_mul u_mul (.clk(clk), .a(a), .b(b), .y(ym));
    fp32_add u_add (.clk(clk), .a(a), .b(b), .sub(sub), .y(ya));
    fp32_div u_div (.clk(clk), .rst_n(rst_n), .start(dstart), .a(a), .b(b),
                    .done(ddone), .y(yd));

    function is_nan;
        input [31:0] v;
        is_nan = (v[30:23] == 8'hFF) && (v[22:0] != 0);
    endfunction

    reg [8*256-1:0] fname;
    integer fd, r, op, k, shown;
    integer nvec [0:3];
    integer nerr [0:3];
    reg [31:0] va, vb, vy, got;
    reg ok;

    initial begin
        if (!$value$plusargs("FPVEC=%s", fname)) fname = "tb/vectors/fp_vectors.hex";
        fd = $fopen(fname, "r");
        if (fd == 0) begin $display("Không mở được %0s", fname); $finish; end
        for (k = 0; k < 4; k = k + 1) begin nvec[k] = 0; nerr[k] = 0; end
        shown = 0;
        repeat (3) @(negedge clk);
        rst_n = 1'b1;

        while (!$feof(fd)) begin
            r = $fscanf(fd, "%d %h %h %h\n", op, va, vb, vy);
            if (r == 4) begin
                @(negedge clk);
                a = va; b = vb; sub = (op == 2);
                if (op == 3) begin
                    dstart = 1'b1; @(negedge clk); dstart = 1'b0;
                    while (!ddone) @(negedge clk);
                    got = yd;
                end else begin
                    repeat (3) @(negedge clk);
                    got = (op == 0) ? ym : ya;
                end
                ok = (got == vy) || (is_nan(got) && is_nan(vy));
                nvec[op] = nvec[op] + 1;
                if (!ok) begin
                    nerr[op] = nerr[op] + 1;
                    if (shown < 10) begin
                        $display("SAI op=%0d a=%h b=%h  HW=%h  mong đợi=%h", op, va, vb, got, vy);
                        shown = shown + 1;
                    end
                end
            end
        end
        $fclose(fd);
        $display("------------------------------------------------");
        $display("fp32_mul : %0d vector, %0d sai", nvec[0], nerr[0]);
        $display("fp32_add : %0d vector, %0d sai", nvec[1], nerr[1]);
        $display("fp32_sub : %0d vector, %0d sai", nvec[2], nerr[2]);
        $display("fp32_div : %0d vector, %0d sai", nvec[3], nerr[3]);
        $display("------------------------------------------------");
        $finish;
    end
endmodule
