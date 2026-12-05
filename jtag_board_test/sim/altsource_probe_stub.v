`timescale 1ns/1ps
// Mô hình thay thế altsource_probe cho mô phỏng: testbench gán thẳng vào .src
module altsource_probe #(
    parameter sld_auto_instance_index = "YES",
    parameter sld_instance_index = 0,
    parameter instance_id = "NONE",
    parameter probe_width = 1,
    parameter source_width = 1,
    parameter source_initial_value = "0",
    parameter enable_metastability = "NO"
)(
    input  wire [probe_width-1:0]  probe,
    output wire [source_width-1:0] source
);
    reg [source_width-1:0] src = 0;
    assign source = src;
endmodule
