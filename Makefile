# Kalman 2D FP32 trên FPGA — mô phỏng, kiểm thử, báo cáo (Icarus Verilog, Linux/WSL).
# Trên Windows + ModelSim dùng sim/*.do; build Quartus dùng fpga/de2i150/build_v2.ps1.
# Python: dùng .venv nếu có (pip install -r requirements.txt), nếu không thì python3 hệ thống.
PY    ?= $(if $(wildcard .venv/bin/python),$(abspath .venv/bin/python),python3)
IV     = iverilog -g2005 -Wall
BUILD  = build
FL     = rtl/filelists
CORE   = -c $(FL)/kalman_core.f
UART   = -c $(FL)/uart.f
TOP    = fpga/de2i150/uart_top/rtl/kalman_top.v
VEC    = tb/vectors
FPVEC  = $(VEC)/fp_vectors.hex
FPCOR  = $(VEC)/fp_corner.hex
TCS    = tc02_cv:60 tc03_zigzag:80 tc04_occlusion:80 tc05_outlier:60 tc06_circle:120 \
         tc08_turn_occl:96 tc09_circle_outlier:120 tc10_accel:100 tc11_long:1000

.PHONY: help all test fp core top fp-corner issue001 core-fsm lint vectors report-all report plots clean
.DEFAULT_GOAL := help

help:
	@echo "make test        toàn bộ hồi quy: fp core top fp-corner issue001 core-fsm (giống CI)"
	@echo "make core        lõi Kalman, 9 kịch bản, so bit-exact với mô hình FP32"
	@echo "make fp          fp32_add/mul/div với 480.576 phép (tự sinh $(FPVEC) nếu thiếu)"
	@echo "make top         toàn hệ thống qua UART, 16 gói (tc07_uart)"
	@echo "make fp-corner | issue001 | core-fsm   kiểm thử góc FP, NaN/Inf, FSM"
	@echo "make lint        Verilator lint (core, uart top, jtag top)"
	@echo "make vectors     sinh lại toàn bộ vector kiểm thử"
	@echo "make report-all  bảng MSE/RMSE + hình tổng hợp -> results/v2/"
	@echo "make report      metrics_v2.md + summary_rmse/max_error.png -> results/v2/"
	@echo "make plots       hình từng kịch bản v1 vs v2 -> results/v2/figures/"
	@echo "make clean       xóa build/"
	@echo "Python: $(PY)"

all test: fp core top fp-corner issue001 core-fsm

$(BUILD):
	mkdir -p $(BUILD)

$(FPVEC):
	cd scripts && $(PY) -B gen_fp_vectors.py

vectors:
	cd scripts && $(PY) -B gen_vectors.py && $(PY) -B gen_fp_vectors.py

fp: $(FPVEC) | $(BUILD)
	$(IV) -o $(BUILD)/fp.vvp -c $(FL)/fp32.f tb/unit/tb_fp32_units.v
	vvp -n $(BUILD)/fp.vvp +FPVEC=$(FPVEC)

core: | $(BUILD)
	$(IV) -o $(BUILD)/core.vvp $(CORE) tb/core/tb_kalman_core.v
	@for tc in $(TCS); do t=$${tc%:*}; n=$${tc#*:}; \
	  vvp -n $(BUILD)/core.vvp +MEAS=$(VEC)/$${t}_meas.hex +OUT=$(VEC)/$${t}_hw.txt +N=$$n | grep "mẫu |"; \
	  (cd scripts && $(PY) -B compare.py $$t) || exit 1; done

top: | $(BUILD)
	$(IV) -o $(BUILD)/top.vvp $(CORE) $(UART) $(TOP) tb/system/tb_kalman_top.v
	vvp -n $(BUILD)/top.vvp +MEAS=$(VEC)/tc07_uart_meas.hex +EXP=$(VEC)/tc07_uart_exp.hex +N=16

fp-corner: | $(BUILD)
	$(PY) -B scripts/gen_fp_corner.py $(FPCOR)
	sha256sum $(FPCOR)
	$(IV) -s tb_fp32_corner -o $(BUILD)/fp-corner.vvp $(CORE) tb/unit/tb_fp32_corner.v
	vvp -n $(BUILD)/fp-corner.vvp +FPVEC=$(FPCOR)

issue001: | $(BUILD)
	$(IV) -s tb_issue001 -o $(BUILD)/issue001.vvp $(CORE) $(UART) tb/core/tb_issue001.v
	vvp -n $(BUILD)/issue001.vvp

core-fsm: | $(BUILD)
	$(IV) -s tb_core_fsm -o $(BUILD)/core-fsm.vvp $(CORE) tb/core/tb_core_fsm.v
	vvp -n $(BUILD)/core-fsm.vvp

J = fpga/de2i150
lint:
	verilator --lint-only -Wall -Wno-fatal --top-module kalman_core -f $(FL)/kalman_core.f
	verilator --lint-only -Wall -Wno-fatal --top-module kalman_top -f $(FL)/kalman_core.f -f $(FL)/uart.f $(TOP)
	verilator --lint-only -Wall -Wno-fatal --top-module kf_jtag_top -f $(FL)/kalman_core.f \
	  $(J)/jtag_selftest/rtl/kf_jtag_top.v $(J)/common/rtl/hex7seg.v $(J)/jtag_selftest/sim/altsource_probe_stub.v

report-all:
	cd scripts && $(PY) -B report_all_tc.py > /dev/null && echo "-> results/v2/metrics_all_tc.md"

report:
	cd scripts && $(PY) -B report_v2.py

plots:
	cd scripts && $(PY) -B plot_results.py all --compare && $(PY) -B plot_results.py tc07_uart --exp --compare

clean:
	rm -rf $(BUILD)
