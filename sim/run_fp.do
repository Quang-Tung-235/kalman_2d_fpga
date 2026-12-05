# ModelSim: kiểm tra từng khối số thực (TC-01).  Chạy từ thư mục gốc dự án:
#   vsim -c -do sim/run_fp.do
vlib work
vlog rtl/core/fp32_mul.v rtl/core/fp32_add.v rtl/core/fp32_div.v tb/tb_fp32_units.v
vsim -c -onfinish stop work.tb_fp32_units +FPVEC=tb/vectors/fp_vectors.hex
run -all
quit -f
