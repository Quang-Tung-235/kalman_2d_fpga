# ModelSim/Questa: chạy lõi Kalman v2 với 9 bộ test vector (ghi thêm cột gated). Từ thư mục gốc dự án:
#   vsim -c -do sim/run_core.do
#   rồi:  python scripts/compare.py tc02_cv   (lặp cho từng tc)
vlib work
vlog -f rtl/filelists/kalman_core.f tb/core/tb_kalman_core.v
foreach {tc n} {tc02_cv 60 tc03_zigzag 80 tc04_occlusion 80 tc05_outlier 60 tc06_circle 120 tc08_turn_occl 96 tc09_circle_outlier 120 tc10_accel 100 tc11_long 1000} {
    vsim -c -onfinish stop work.tb_kalman_core +MEAS=tb/vectors/${tc}_meas.hex +OUT=tb/vectors/${tc}_hw.txt +N=$n
    run -all
    quit -sim
}
quit -f
