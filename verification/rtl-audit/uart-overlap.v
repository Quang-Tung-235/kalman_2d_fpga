`timescale 1ns/1ps

module uart_overlap;
    localparam real BIT_NS = 1.0e9 / 115200.0;
    reg clk = 0, key = 0, rx = 1;
    wire tx;
    wire [17:0] led;
    integer completions = 0, busy_completions = 0, tx_starts = 0;
    always #10 clk = ~clk;
    kalman_top dut(clk, key, rx, tx, led);

    always @(posedge clk) begin
        if (dut.kf_done) begin
            completions = completions + 1;
            if (dut.pb_busy) busy_completions = busy_completions + 1;
            $display("UART completion=%0d builder_busy=%0d time=%0t", completions, dut.pb_busy, $time);
        end
        if (dut.tx_start) tx_starts = tx_starts + 1;
    end

    task send_byte;
        input [7:0] data;
        integer i;
        begin
            rx = 0;
            #(BIT_NS);
            for (i = 0; i < 8; i = i + 1) begin
                rx = data[i];
                #(BIT_NS);
            end
            rx = 1;
            #(BIT_NS);
        end
    endtask

    task send_packet;
        input [31:0] x, y;
        reg [63:0] payload;
        reg [7:0] checksum;
        integer i;
        begin
            payload = {y, x};
            checksum = 0;
            send_byte(8'haa);
            send_byte(8'h55);
            for (i = 0; i < 8; i = i + 1) begin
                checksum = checksum ^ payload[8*i +: 8];
                send_byte(payload[8*i +: 8]);
            end
            send_byte(checksum);
        end
    endtask

    initial begin
        #200 key = 1;
        #2000;
        send_packet(32'h3f800000, 32'h40000000);
        send_packet(32'h40000000, 32'h3f800000);
        #3_000_000;
        $display("UART overlap completions=%0d busy_completions=%0d output_bytes=%0d",
                 completions, busy_completions, tx_starts);
        if (completions != 2) $fatal(1, "FAIL experiment did not drive two core completions");
        if (tx_starts != 38) $fatal(1, "FAIL two requests produced fewer than two replies");
        $finish;
    end
endmodule
