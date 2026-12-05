`timescale 1ns/1ps
// ============================================================================
// kalman_top.v — Top-level trên DE2i-150
//
//   Laptop --USB-UART (3,3 V)--> GPIO[0] --> uart_rx --> packet_parser --> kalman_core
//   Laptop <--USB-UART (3,3 V)-- GPIO[1] <-- uart_tx <-- packet_builder <-- (done)
//
//   KEY[0]     : nhấn = reset (đặt lại FSM, x̂ = 0, P = 100·I)
//   LEDR[17]   : nhấp nháy ~1,5 Hz -> mạch đang chạy
//   LEDR[16]   : đảo trạng thái mỗi gói đúng -> thấy nhấp nháy khi có dữ liệu
//   LEDR[15]   : có gói sai checksum (giữ sáng tới khi reset)
//   LEDR[14]   : gói gần nhất là "mất mẫu đo" (chỉ dự đoán)
//   LEDR[13]   : có lỗi khung UART (stop bit sai), giữ sáng tới khi reset
//   LEDR[12]   : mẫu gần nhất bị loại bởi innovation gate (gated)
//   LEDR[11:0] : số chu kỳ clock của lần lọc gần nhất (nhị phân) -> đo độ trễ trên board
// ============================================================================
module kalman_top (
    input  wire        CLOCK_50,
    input  wire [0:0]  KEY,
    input  wire        UART_RX,     // GPIO[0] (PIN_G16) <- TXD của mạch USB-UART
    output wire        UART_TX,     // GPIO[1] (PIN_F17) -> RXD của mạch USB-UART
    output wire [17:0] LEDR
);
    localparam CLK_HZ = 50_000_000;
    localparam BAUD   = 115_200;

    // ---------------- reset: KEY[0] (đã chống dội trên board) -> đồng bộ 2 FF ----------------
    reg [1:0] rst_sync;
    always @(posedge CLOCK_50 or negedge KEY[0])
        if (!KEY[0]) rst_sync <= 2'b00;
        else         rst_sync <= {rst_sync[0], 1'b1};
    wire rst_n = rst_sync[1];

    // ---------------- nhận ----------------
    wire [7:0] rx_byte;
    wire       rx_valid, rx_ferr;
    uart_rx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_rx (
        .clk(CLOCK_50), .rst_n(rst_n), .rx(UART_RX),
        .data(rx_byte), .valid(rx_valid), .frame_err(rx_ferr)
    );

    wire        pkt_valid, pkt_err, meas_valid;
    wire [31:0] z_x, z_y;
    packet_parser u_parser (
        .clk(CLOCK_50), .rst_n(rst_n), .rx_data(rx_byte), .rx_valid(rx_valid),
        .pkt_valid(pkt_valid), .pkt_err(pkt_err),
        .z_x(z_x), .z_y(z_y), .meas_valid(meas_valid)
    );

    // ---------------- lõi Kalman ----------------
    wire        kf_done, kf_busy, kf_gated, kf_trk;
    wire [31:0] x_est, vx_est, y_est, vy_est;
    wire [2:0]  kf_step;
    wire [15:0] kf_cycles;
    kalman_core u_kf (
        .clk(CLOCK_50), .rst_n(rst_n),
        .start(pkt_valid & ~kf_busy), .meas_valid(meas_valid),
        .z_x(z_x), .z_y(z_y),
        .done(kf_done), .busy(kf_busy),
        .x_est(x_est), .vx_est(vx_est), .y_est(y_est), .vy_est(vy_est),
        .step(kf_step), .cycles(kf_cycles),
        .gated(kf_gated), .trk(kf_trk)
    );

    // ---------------- gửi ----------------
    wire [7:0] tx_byte;
    wire       tx_start, tx_busy, pb_busy;
    packet_builder u_builder (
        .clk(CLOCK_50), .rst_n(rst_n), .send(kf_done),
        .x(x_est), .vx(vx_est), .y(y_est), .vy(vy_est),
        .tx_data(tx_byte), .tx_start(tx_start), .tx_busy(tx_busy), .busy(pb_busy)
    );
    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_tx (
        .clk(CLOCK_50), .rst_n(rst_n), .data(tx_byte), .start(tx_start),
        .tx(UART_TX), .busy(tx_busy)
    );

    // ---------------- LED trạng thái ----------------
    reg [24:0] hb;
    reg        led_pkt, led_cserr, led_pred, led_ferr;
    always @(posedge CLOCK_50 or negedge rst_n) begin
        if (!rst_n) begin
            hb <= 0; led_pkt <= 1'b0; led_cserr <= 1'b0; led_pred <= 1'b0; led_ferr <= 1'b0;
        end else begin
            hb <= hb + 1'b1;
            if (pkt_valid) begin led_pkt <= ~led_pkt; led_pred <= ~meas_valid; end
            if (pkt_err)   led_cserr <= 1'b1;
            if (rx_ferr)   led_ferr  <= 1'b1;
        end
    end

    assign LEDR[17]    = hb[24];
    assign LEDR[16]    = led_pkt;
    assign LEDR[15]    = led_cserr;
    assign LEDR[14]    = led_pred;
    assign LEDR[13]    = led_ferr;
    assign LEDR[12]    = kf_gated;
    assign LEDR[11:0]  = kf_cycles[11:0];
endmodule
