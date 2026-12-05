`timescale 1ns/1ps
// ============================================================================
// board_io_test_top.v — BÀI TEST 1: kiểm tra phần cứng DE2i-150 + đường JTAG
//
//   Chạy độc lập (không cần PC):
//     LEDR[17:0]  = SW[17:0]                 -> gạt công tắc nào, LED đỏ đó sáng
//     LEDG[3:0]   = KEY[3:0] đang nhấn       -> nhấn nút nào, LED xanh đó sáng
//     LEDG[7:4]   = đèn chạy 4 Hz            -> thấy clock 50 MHz đang chạy
//     LEDG[8]     = nhấp nháy 1 Hz
//     HEX7-HEX6   = giây 00..99 (thập phân)  -> đếm đúng 1 giây/lần = clock đúng 50 MHz
//     HEX5-HEX4   = số lần nhấn KEY (hex)
//     HEX3-HEX0   = SW[15:0] dạng hex
//
//   Qua JTAG (USB-Blaster, In-System Sources & Probes, tên "IOT0"):
//     probe  [17:0]  SW,  [21:18] KEY (1 = nhả),  [55:24] bộ đếm clock mã Gray 32 bit
//     source [17:0]  LEDR, [26:18] LEDG, [27] ghi đè LED, [28] ghi đè HEX,
//            [63:32] 8 chữ số hex cho HEX7..HEX0  -> PC điều khiển LED/HEX
// ============================================================================
module board_io_test_top (
    input  wire        CLOCK_50,
    input  wire [3:0]  KEY,
    input  wire [17:0] SW,
    output wire [17:0] LEDR,
    output wire [8:0]  LEDG,
    output wire [6:0]  HEX0, HEX1, HEX2, HEX3, HEX4, HEX5, HEX6, HEX7
);
    wire clk = CLOCK_50;

    // ---------------- đồng bộ đầu vào ----------------
    reg [17:0] sw_s1 = 0, sw_s = 0;
    reg [3:0]  key_s1 = 4'hF, key_s = 4'hF, key_d = 4'hF;
    always @(posedge clk) begin
        sw_s1 <= SW;  sw_s  <= sw_s1;
        key_s1 <= KEY; key_s <= key_s1; key_d <= key_s;
    end
    wire [3:0] key_press = key_d & ~key_s;          // cạnh xuống = vừa nhấn

    // ---------------- bộ đếm thời gian ----------------
    reg [25:0] div1s = 0;
    reg [3:0]  sec_lo = 0, sec_hi = 0;
    reg        tick_1hz = 1'b0;
    always @(posedge clk) begin
        if (div1s == 26'd49_999_999) begin
            div1s <= 0; tick_1hz <= ~tick_1hz;
            if (sec_lo == 4'd9) begin
                sec_lo <= 0; sec_hi <= (sec_hi == 4'd9) ? 4'd0 : sec_hi + 4'd1;
            end else sec_lo <= sec_lo + 4'd1;
        end else div1s <= div1s + 26'd1;
    end

    reg [23:0] div4hz = 0;
    reg [3:0]  run = 4'b0001;
    always @(posedge clk) begin
        if (div4hz == 24'd12_499_999) begin div4hz <= 0; run <= {run[2:0], run[3]}; end
        else div4hz <= div4hz + 24'd1;
    end

    reg [7:0] key_cnt = 0;
    always @(posedge clk) if (|key_press) key_cnt <= key_cnt + 8'd1;

    // bộ đếm clock 32 bit + mã Gray: mỗi chu kỳ chỉ đổi 1 bit -> JTAG đọc lệch pha vẫn đúng ±1
    reg [31:0] bc = 0, gc = 0;
    always @(posedge clk) begin bc <= bc + 32'd1; gc <= bc ^ (bc >> 1); end

    // ---------------- JTAG: In-System Sources & Probes ----------------
    wire [63:0] src;
    wire [55:0] prb = {gc, 2'b00, key_s, sw_s};
    altsource_probe #(
        .sld_auto_instance_index("YES"), .sld_instance_index(0), .instance_id("IOT0"),
        .probe_width(56), .source_width(64), .source_initial_value("0"),
        .enable_metastability("NO")
    ) u_issp (.probe(prb), .source(src));

    wire        led_ov = src[27];
    wire        hex_ov = src[28];

    // ---------------- đầu ra ----------------
    assign LEDR = led_ov ? src[17:0]  : sw_s;
    assign LEDG = led_ov ? src[26:18] : {tick_1hz, run, ~key_s};

    wire [4:0] d [0:7];
    assign d[7] = hex_ov ? {1'b0, src[63:60]} : {1'b0, sec_hi};
    assign d[6] = hex_ov ? {1'b0, src[59:56]} : {1'b0, sec_lo};
    assign d[5] = hex_ov ? {1'b0, src[55:52]} : {1'b0, key_cnt[7:4]};
    assign d[4] = hex_ov ? {1'b0, src[51:48]} : {1'b0, key_cnt[3:0]};
    assign d[3] = hex_ov ? {1'b0, src[47:44]} : {1'b0, sw_s[15:12]};
    assign d[2] = hex_ov ? {1'b0, src[43:40]} : {1'b0, sw_s[11:8]};
    assign d[1] = hex_ov ? {1'b0, src[39:36]} : {1'b0, sw_s[7:4]};
    assign d[0] = hex_ov ? {1'b0, src[35:32]} : {1'b0, sw_s[3:0]};

    hex7seg h0 (.sym(d[0]), .seg(HEX0));
    hex7seg h1 (.sym(d[1]), .seg(HEX1));
    hex7seg h2 (.sym(d[2]), .seg(HEX2));
    hex7seg h3 (.sym(d[3]), .seg(HEX3));
    hex7seg h4 (.sym(d[4]), .seg(HEX4));
    hex7seg h5 (.sym(d[5]), .seg(HEX5));
    hex7seg h6 (.sym(d[6]), .seg(HEX6));
    hex7seg h7 (.sym(d[7]), .seg(HEX7));
endmodule
