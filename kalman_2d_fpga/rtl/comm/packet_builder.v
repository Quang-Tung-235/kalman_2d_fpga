`timescale 1ns/1ps
// ============================================================================
// packet_builder.v — Đóng gói FPGA -> PC (19 byte) và đẩy từng byte sang uart_tx
//
//   byte:  0    1    2..5   6..9   10..13   14..17   18
//          55   AA   x̂      vx     ŷ        vy       CS = XOR 16 byte payload
//   Float32 little-endian (Python: struct.unpack('<4f', payload)).
//   Header đảo chiều (55 AA) để không nhầm với gói PC -> FPGA (AA 55).
// ============================================================================
module packet_builder (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        send,          // xung: lõi Kalman vừa xong (done)
    input  wire [31:0] x,
    input  wire [31:0] vx,
    input  wire [31:0] y,
    input  wire [31:0] vy,
    output reg  [7:0]  tx_data,
    output reg         tx_start,
    input  wire        tx_busy,
    output wire        busy
);
    localparam S_IDLE = 2'd0, S_SEND = 2'd1, S_HOLD = 2'd2, S_WAIT = 2'd3;
    localparam NBYTE  = 19;

    reg [1:0]   state;
    reg [4:0]   idx;
    reg [127:0] pay;                    // {vy, y, vx, x}: byte i của payload = pay[8i +: 8]

    // checksum = XOR 16 byte payload
    reg [7:0] cs;
    integer i;
    always @* begin
        cs = 8'h00;
        for (i = 0; i < 16; i = i + 1) cs = cs ^ pay[8*i +: 8];
    end

    // byte thứ idx của gói
    reg [7:0] cur;
    always @* begin
        if (idx == 5'd0)       cur = 8'h55;
        else if (idx == 5'd1)  cur = 8'hAA;
        else if (idx == 5'd18) cur = cs;
        else                   cur = pay[8*(idx - 2) +: 8];
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; idx <= 0; pay <= 0; tx_data <= 0; tx_start <= 1'b0;
        end else begin
            tx_start <= 1'b0;
            case (state)
            S_IDLE: if (send) begin
                        pay <= {vy, y, vx, x};          // chốt kết quả
                        idx <= 0; state <= S_SEND;
                    end
            S_SEND: if (!tx_busy) begin
                        tx_data <= cur; tx_start <= 1'b1; state <= S_HOLD;
                    end
            S_HOLD: state <= S_WAIT;                    // chờ uart_tx bật busy
            S_WAIT: if (!tx_busy) begin
                        if (idx == NBYTE - 1) state <= S_IDLE;
                        else begin idx <= idx + 1'b1; state <= S_SEND; end
                    end
            endcase
        end
    end

    assign busy = (state != S_IDLE);
endmodule
