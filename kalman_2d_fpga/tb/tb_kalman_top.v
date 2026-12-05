// ============================================================================
// tb_kalman_top.v — Testbench toàn hệ thống qua UART (PC giả lập <-> kalman_top)
//
//   Testbench đóng vai laptop: gửi gói 11 byte qua chân UART_RX ở 115200 baud,
//   nhận gói 19 byte từ chân UART_TX, kiểm tra header + checksum, so x̂ với file mong đợi.
//   Kịch bản thêm:
//     - rác trước header (parser phải tự dò lại header)
//     - 1 gói sai checksum (FPGA phải bỏ qua, không trả lời, LEDR[15] sáng)
//     - mẫu NaN (mất vật thể) -> FPGA chỉ dự đoán
//   +MEAS=<file> +EXP=<file> +N=<số mẫu>
// ============================================================================
`timescale 1ns/1ps
module tb_kalman_top;
    localparam real BIT_NS = 1.0e9 / 115200.0;       // 8680,6 ns mỗi bit
    localparam MAXN = 256;

    reg clk = 1'b0;
    always #10 clk = ~clk;

    reg        key0 = 1'b0;
    reg        pc_tx = 1'b1;                          // laptop -> FPGA
    wire       fpga_tx;                               // FPGA -> laptop
    wire [17:0] ledr;

    kalman_top dut (.CLOCK_50(clk), .KEY(key0), .UART_RX(pc_tx), .UART_TX(fpga_tx), .LEDR(ledr));

    // ------------------------------------------------ laptop gửi 1 byte
    task send_byte(input [7:0] b);
        integer i;
        begin
            pc_tx = 1'b0; #(BIT_NS);                  // start
            for (i = 0; i < 8; i = i + 1) begin pc_tx = b[i]; #(BIT_NS); end
            pc_tx = 1'b1; #(BIT_NS);                  // stop
        end
    endtask

    task send_packet(input [31:0] x, input [31:0] y, input bad_cs);
        reg [7:0] cs;
        integer i;
        begin
            cs = 0;
            for (i = 0; i < 4; i = i + 1) cs = cs ^ x[8*i +: 8] ^ y[8*i +: 8];
            if (bad_cs) cs = ~cs;
            send_byte(8'hAA); send_byte(8'h55);
            for (i = 0; i < 4; i = i + 1) send_byte(x[8*i +: 8]);   // little-endian
            for (i = 0; i < 4; i = i + 1) send_byte(y[8*i +: 8]);
            send_byte(cs);
        end
    endtask

    // ------------------------------------------------ laptop nhận byte (chạy nền)
    reg [7:0] rxq [0:4095];
    integer   rxn = 0;
    integer   j;
    reg [7:0] rb;
    always begin
        @(negedge fpga_tx);
        #(BIT_NS / 2);
        if (fpga_tx == 1'b0) begin
            for (j = 0; j < 8; j = j + 1) begin #(BIT_NS); rb[j] = fpga_tx; end
            #(BIT_NS);
            if (fpga_tx !== 1'b1) $display("LỖI: stop bit sai");
            rxq[rxn] = rb; rxn = rxn + 1;
        end
    end

    // ------------------------------------------------ dữ liệu
    reg [31:0] meas [0:2*MAXN-1];
    reg [31:0] expv [0:4*MAXN-1];
    reg [8*256-1:0] f_meas, f_exp;
    integer n, k, base, i, errs, pkts;
    reg [7:0] cs;
    reg [31:0] got [0:3];
    real t_send, t_rt, t_max;

    initial begin
        if (!$value$plusargs("MEAS=%s", f_meas)) f_meas = "tb/vectors/tc07_uart_meas.hex";
        if (!$value$plusargs("EXP=%s",  f_exp))  f_exp  = "tb/vectors/tc07_uart_exp.hex";
        if (!$value$plusargs("N=%d",    n))      n      = 16;
        $readmemh(f_meas, meas, 0, 2*n-1);
        $readmemh(f_exp,  expv, 0, 4*n-1);
        errs = 0; pkts = 0; t_max = 0;

        #200; key0 = 1'b1;                            // nhả reset
        #2000;

        // rác trước gói đầu: parser phải bỏ qua
        send_byte(8'h12); send_byte(8'hAA); send_byte(8'h00);

        for (k = 0; k < n; k = k + 1) begin
            if (k == 3) begin                         // chèn 1 gói sai checksum
                base = rxn;
                send_packet(32'h43480000, 32'h43480000, 1'b1);
                #(BIT_NS * 40);
                if (rxn != base) begin $display("LỖI: FPGA trả lời gói sai checksum"); errs = errs + 1; end
                else $display("Gói sai checksum bị bỏ qua: OK (LEDR[15] = %b)", ledr[15]);
            end
            base = rxn;
            t_send = $realtime;
            send_packet(meas[2*k], meas[2*k+1], 1'b0);
            wait (rxn == base + 19);
            t_rt = ($realtime - t_send) / 1.0e6;      // ms
            if (t_rt > t_max) t_max = t_rt;
            // kiểm tra gói nhận
            cs = 0;
            for (i = 2; i < 18; i = i + 1) cs = cs ^ rxq[base + i];
            if (rxq[base] != 8'h55 || rxq[base+1] != 8'hAA || rxq[base+18] != cs) begin
                $display("LỖI: header/checksum gói trả về, mẫu %0d", k); errs = errs + 1;
            end
            for (i = 0; i < 4; i = i + 1)
                got[i] = {rxq[base+2+4*i+3], rxq[base+2+4*i+2], rxq[base+2+4*i+1], rxq[base+2+4*i]};
            for (i = 0; i < 4; i = i + 1)
                if (got[i] != expv[4*k+i]) begin
                    $display("LỖI: mẫu %0d phần tử %0d: FPGA %h, mong đợi %h", k, i, got[i], expv[4*k+i]);
                    errs = errs + 1;
                end
            pkts = pkts + 1;
            $display("mẫu %2d  z=(%h,%h)  x̂=%h vx=%h ŷ=%h vy=%h  vòng %.3f ms  LEDR[14]=%b chu kỳ=%0d",
                     k, meas[2*k], meas[2*k+1], got[0], got[1], got[2], got[3], t_rt, ledr[14], ledr[11:0]);
        end
        $display("------------------------------------------------");
        $display("%0d gói, %0d lỗi, thời gian vòng PC->FPGA->PC lớn nhất %.3f ms", pkts, errs, t_max);
        $finish;
    end
endmodule
