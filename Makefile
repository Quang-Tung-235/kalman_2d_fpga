# Mô phỏng nhanh bằng Icarus Verilog (Linux/WSL).  Trên Windows + ModelSim dùng sim/*.do
# Python: dùng .venv nếu có (pip install -r requirements.txt), nếu không thì python3 hệ thống.
PY ?= $(if $(wildcard .venv/bin/python),$(abspath .venv/bin/python),python3)
IV = iverilog -g2005 -Wall
CORE = rtl/core/*.v
COMM = rtl/comm/*.v
TCS  = tc02_cv:60 tc03_zigzag:80 tc04_occlusion:80 tc05_outlier:60 tc06_circle:120 tc08_turn_occl:96 tc09_circle_outlier:120 tc10_accel:100 tc11_long:1000

.PHONY: all test vectors fp core top clean
all test: core fp top fp-corner issue001 core-fsm
vectors:
	cd scripts && $(PY) gen_vectors.py && $(PY) gen_fp_vectors.py
fp:
	$(IV) -o build_fp.vvp rtl/core/fp32_mul.v rtl/core/fp32_add.v rtl/core/fp32_div.v tb/tb_fp32_units.v
	vvp -n build_fp.vvp +FPVEC=tb/vectors/fp_vectors.hex
core:
	$(IV) -o build_core.vvp $(CORE) tb/tb_kalman_core.v
	@for tc in $(TCS); do t=$${tc%:*}; n=$${tc#*:}; \
	  vvp -n build_core.vvp +MEAS=tb/vectors/$${t}_meas.hex +OUT=tb/vectors/$${t}_hw.txt +N=$$n | grep "mẫu |"; \
	  (cd scripts && $(PY) -B compare.py $$t) || exit 1; done
top:
	$(IV) -o build_top.vvp $(CORE) $(COMM) rtl/top/kalman_top.v tb/tb_kalman_top.v
	vvp -n build_top.vvp +MEAS=tb/vectors/tc07_uart_meas.hex +EXP=tb/vectors/tc07_uart_exp.hex +N=16
clean:
	rm -f *.vvp $(AUDIT)/*.vvp

# Independent RTL audit. Keep generated artifacts outside the existing build targets.
AUDIT = verification/rtl-audit
AUDIT_PYTHON ?= $(PY)
FP_CORNER_VECTORS = tb/vectors/fp_corner.hex

.PHONY: lint fp-corner issue001 core-fsm
lint:
	bash $(AUDIT)/lint.sh

fp-corner:
	$(AUDIT_PYTHON) scripts/gen_fp_corner.py $(FP_CORNER_VECTORS)
	sha256sum $(FP_CORNER_VECTORS)
	$(IV) -s tb_fp32_corner -o $(AUDIT)/fp-corner.vvp $(CORE) tb/tb_fp32_corner.v
	vvp -n $(AUDIT)/fp-corner.vvp +FPVEC=$(FP_CORNER_VECTORS)

issue001:
	$(IV) -s tb_issue001 -o $(AUDIT)/issue001.vvp $(CORE) $(COMM) tb/tb_issue001.v
	vvp -n $(AUDIT)/issue001.vvp

core-fsm:
	$(IV) -s tb_core_fsm -o $(AUDIT)/core-fsm.vvp $(CORE) tb/tb_core_fsm.v
	vvp -n $(AUDIT)/core-fsm.vvp

report-all:
	cd scripts && $(PY) -B report_all_tc.py > /dev/null && echo "-> results/v2/metrics_all_tc.md"
