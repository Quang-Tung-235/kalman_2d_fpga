`timescale 1ns/1ps

// Attach to the unchanged UART testbench to identify waits and bound simulation time.
module uart_regression_monitor;
    integer received_bytes = 0;
    integer packets = 0;
    integer parse_errors = 0;
    integer completed = 0;
    integer tx_bytes = 0;
    always @(posedge tb_kalman_top.clk) begin
        if (tb_kalman_top.dut.rx_valid) begin
            received_bytes = received_bytes + 1;
            if (packets == 0)
                $display("MON rx time=%0t byte=%02h", $time, tb_kalman_top.dut.rx_byte);
        end
        if (tb_kalman_top.dut.pkt_valid) packets = packets + 1;
        if (tb_kalman_top.dut.pkt_err) parse_errors = parse_errors + 1;
        if (tb_kalman_top.dut.kf_done) completed = completed + 1;
        if (tb_kalman_top.dut.tx_start) tx_bytes = tx_bytes + 1;
    end
    task snapshot;
        begin
            $display("MON time=%0t sample=%0d rx=%0d pkt=%0d packet_err=%0d core_done=%0d tx=%0d tb_rx=%0d",
                     $time, tb_kalman_top.k, received_bytes, packets, parse_errors, completed,
                     tx_bytes, tb_kalman_top.rxn);
        end
    endtask
    initial begin
        #4_000_000;
        snapshot();
        #56_000_000;
        snapshot();
        $fatal(1, "FAIL unchanged UART regression exceeded 60 ms simulation time");
    end
endmodule
