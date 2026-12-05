# ModelSim: kiểm tra từng khối số thực (TC-01).  Chạy từ thư mục gốc dự án:
#   vsim -c -do sim/run_fp.do     (cần tb/vectors/fp_vectors.hex: make vectors hoặc python scripts/gen_fp_vectors.py)
vlib work
vlog -f rtl/filelists/fp32.f tb/unit/tb_fp32_units.v
vsim -c -onfinish stop work.tb_fp32_units +FPVEC=tb/vectors/fp_vectors.hex
run -all
quit -f
