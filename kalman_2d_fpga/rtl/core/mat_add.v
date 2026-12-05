`timescale 1ns/1ps
// ============================================================================
// mat_add.v — Bộ cộng/trừ ma trận: N bộ cộng FP32 chạy song song
//   N = 16 cho ma trận 4x4 (matrix_add_1), N = 4 cho vectơ 4x1 (matrix_add_2, _3)
//   y[i] = a[i] + b[i]  (sub = 0)  hoặc  a[i] - b[i]  (sub = 1)
//   Cả ma trận xong cùng lúc, sau LAT = 3 chu kỳ.
// ============================================================================
module mat_add #(
    parameter N = 16
)(
    input  wire              clk,
    input  wire              rst_n,
    input  wire              in_valid,
    input  wire              sub,
    input  wire [32*N-1:0]   a,
    input  wire [32*N-1:0]   b,
    output wire [32*N-1:0]   y,
    output wire              out_valid
);
    localparam LAT = 3;

    genvar g;
    generate
        for (g = 0; g < N; g = g + 1) begin : g_lane
            fp32_add u_add (
                .clk(clk), .a(a[32*g +: 32]), .b(b[32*g +: 32]),
                .sub(sub), .y(y[32*g +: 32])
            );
        end
    endgenerate

    reg [LAT-1:0] v_sr;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) v_sr <= {LAT{1'b0}};
        else        v_sr <= {v_sr[LAT-2:0], in_valid};
    end
    assign out_valid = v_sr[LAT-1];
endmodule
