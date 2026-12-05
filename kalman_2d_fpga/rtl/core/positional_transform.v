`timescale 1ns/1ps
// ============================================================================
// positional_transform.v — Biến đổi vị trí (positional transformation)
//   H = [1 0 0 0; 0 0 1 0] chỉ gồm 0 và 1, nên mọi phép nhân với H
//   chỉ là CHỌN LẠI phần tử -> toàn bộ module này chỉ là nối dây,
//   không có bộ nhân, không có bộ cộng, không có thanh ghi.
//
//   Ma trận vào/ra dạng phẳng trong khung 4x4: (r,c) ở [32*(4r+c) +: 32]
// ============================================================================
module positional_transform (
    input  wire [511:0] Pp,     // P⁻ (4x4)
    input  wire [511:0] K,      // K (4x2, nằm ở cột 0, 1 của khung 4x4)
    input  wire [511:0] xp,     // x̂⁻ (4x1, nằm ở cột 0)
    output wire [511:0] PHt,    // P⁻Hᵀ (4x2): cột 0 = cột 0 của P⁻, cột 1 = cột 2 của P⁻
    output wire [127:0] HPHt,   // HP⁻Hᵀ (2x2) = [P⁻00 P⁻02; P⁻20 P⁻22], thứ tự 00,01,10,11
    output wire [511:0] KH,     // K·H (4x4): hàng i = [K_i0, 0, K_i1, 0]
    output wire [511:0] Hx      // H·x̂⁻ (2x1, cột 0) = [x̂⁻0; x̂⁻2]
);
    localparam [31:0] ZERO = 32'h00000000;

    function [31:0] el;
        input [511:0] M;
        input integer r, c;
        begin
            el = M[32 * (4 * r + c) +: 32];
        end
    endfunction

    genvar r, c;
    generate
        for (r = 0; r < 4; r = r + 1) begin : g_row
            for (c = 0; c < 4; c = c + 1) begin : g_col
                // P⁻Hᵀ: lấy cột 0 và cột 2 của P⁻
                assign PHt[32*(4*r+c) +: 32] = (c == 0) ? el(Pp, r, 0) :
                                               (c == 1) ? el(Pp, r, 2) : ZERO;
                // K·H: cột 0 = K cột 0, cột 2 = K cột 1, còn lại 0
                assign KH[32*(4*r+c) +: 32]  = (c == 0) ? el(K, r, 0) :
                                               (c == 2) ? el(K, r, 1) : ZERO;
                // H·x̂⁻: phần tử (0,0) = x̂⁻0, (1,0) = x̂⁻2
                assign Hx[32*(4*r+c) +: 32]  = (r == 0 && c == 0) ? el(xp, 0, 0) :
                                               (r == 1 && c == 0) ? el(xp, 2, 0) : ZERO;
            end
        end
    endgenerate

    // HP⁻Hᵀ: lấy 4 phần tử ở giao của hàng {0,2} và cột {0,2}
    assign HPHt[ 31: 0] = el(Pp, 0, 0);
    assign HPHt[ 63:32] = el(Pp, 0, 2);
    assign HPHt[ 95:64] = el(Pp, 2, 0);
    assign HPHt[127:96] = el(Pp, 2, 2);
endmodule
