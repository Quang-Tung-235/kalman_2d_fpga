# Lint and synthesis warning classification

Verilator 5.020 strict lint exited 1 for core (5 warnings), UART top (11), and JTAG top (22). The grouped rows below account for every warning in all three runs, including repeated core warnings. [Core](lint-core.log) · [UART](lint-uart.log) · [JTAG](lint-jtag.log)

| Scope and diagnostic | Signal or location | Classification and reason |
| --- | --- | --- |
| Common `WIDTHEXPAND` | `mat_mul.v:47`, column index `c` | Benign. Unsigned 2-bit `c` is zero-extended. The row-major element index spans 0–15 and its bit offset fits the 512-bit bus. |
| Common `UNUSEDSIGNAL` | `kalman_core.v:148`, `Hx_f` | Benign. The residual datapath uses the same two positions directly via `xp[0]` and `xp[2]`. |
| Common `UNUSEDSIGNAL` | `kalman_core.v:170`, `mm1_ot[3:2]` | Benign. Destination and index fit the consumed tag fields. |
| Common `UNUSEDSIGNAL` | `kalman_core.v:171`, `a2_ov` | Benign with current fixed latencies. The two matrix-add blocks launch together in `ST_S3A` and have the same pipeline depth. Changing one latency independently would require a handshake change. |
| Common `UNUSEDSIGNAL` | `kalman_core.v:173`, `a2_y[127:64]` | Benign. Only two axes contribute to the residual. |
| UART `WIDTHEXPAND` | `uart_tx.v:35`, `ccnt` | Benign for the configured clock and baud. The 9-bit counter represents the terminal value 433 and is zero-extended for comparison. |
| UART `WIDTHEXPAND` | `uart_rx.v:36`, `dcnt` | Benign for the configured clock and baud. The 5-bit counter represents the terminal value 26 and is zero-extended for comparison. |
| UART `UNUSEDSIGNAL` | `kalman_top.v:51,53,54`, `kf_trk`, `kf_step`, `kf_cycles[15:12]` | Benign. UART/LED outputs do not expose track or step, and the LED field is 12 bits. Observed single-step latency is at most 131 cycles in the regression. |
| UART `UNUSEDSIGNAL` | `kalman_top.v:67`, `pb_busy` | Real issue R-01 when requests are pipelined. The core starts even if the reply path is busy. Two back-to-back requests produced two core completions and one 19-byte reply. [Reproducer](uart-overlap.log) |
| JTAG `DECLFILENAME` | `hex7seg.v:30`, `bin2bcd16` | Benign. Helper module is declared alongside the display decoder. |
| JTAG `DECLFILENAME` | `altsource_probe_stub.v:3` | Benign. Explicit simulation replacement uses the vendor module name for binding. |
| JTAG `UNUSEDSIGNAL` | `kf_jtag_top.v:33,34`, `KEY[3:2]`, `SW[17:2]` | Benign. Upper physical controls are unused by this design. |
| JTAG `UNUSEDSIGNAL` | `kf_jtag_top.v:49,51,53`, `in_src[67:65]`, `ct_src[3:2]`, `ou_src` | Benign. Reserved or unused JTAG source fields in the existing probe layout. |
| JTAG `UNUSEDSIGNAL` | `kf_jtag_top.v:105`, `m_q[83:82]` | Benign. The ROM word uses measurement bits, 16 cycles bits, and two flags below bit 82. |
| JTAG `UNUSEDSIGNAL` | `kf_jtag_top.v:229`, `bcd_m[19:12]`, `bcd_l[19:16]` | Benign for the supplied self-test. It displays a match count from 0 through 400 and a four-digit per-sample cycle count. |
| JTAG `UNUSEDPARAM` and `UNUSEDSIGNAL` | Stub lines 4–6, 9–10 and 12, five vendor parameters and `probe` | Benign in smoke testing. The stub retains the interface but does not implement vendor indexing, metastability settings, source initialization options, or probe capture. |
| JTAG `SYNCASYNCNET` | `kf_jtag_top.v:33`, vector `KEY` | Benign vector-level diagnostic. Separate bits serve different roles. `KEY[0]` is the asynchronous reset source and `KEY[1]` enters the synchronous button shift register. |

Yosys 0.33 issued 15 unique register-array lowering messages for each design. These are benign storage inferences. In `kalman_core.v` they cover `Sm`, `Pp`, `KHP`, `K`, `APAt`, `AP`, `Ke`, `xp`, `P`, `xh`, and `e_r`. In `mat_mul.v` they cover `mode_sr`, `tag_sr`, `s23_d`, and `s01_d`. Parameter derivation repeats four `mat_mul` messages. [Core synthesis](yosys-core.log) · [UART synthesis](yosys-uart.log) · [JTAG synthesis](yosys-jtag.log.gz)

The JTAG intermediate `-run begin:fine` flow warned about 186 undriven process-temporary bits for `m_q` and `e_q` after `memory_dff` merged their output registers into the ROMs. The complete generic `synth -noabc` flow maps the memories and reports zero check problems. The intermediate diagnostics are benign for this full flow. Launch JTAG synthesis from the ROM directory so the source's default `$readmemh` paths resolve. The simulation stub supports hierarchy and generic synthesis only. Vendor IP behavior, placement, and timing are NOT_RUN. [Intermediate JTAG log](yosys-jtag-coarse.log) · [Full JTAG log](yosys-jtag.log.gz)
