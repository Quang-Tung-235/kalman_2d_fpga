# research/ — nghiên cứu thuật toán có kiểm soát

Mọi thay đổi thuật toán đi theo quy tắc đăng ký trước trong [specs/benchmark-spec.md](../specs/benchmark-spec.md).
Quy tắc gồm: chia tập dev/valid/held-out, chỉ số chính và tiêu chí chọn.

| Mục | Nội dung |
|---|---|
| [hypotheses.md](hypotheses.md) | Danh sách giả thuyết cải tiến, xếp theo ưu tiên |
| [experiment-registry.jsonl](experiment-registry.jsonl) | Sổ đăng ký thí nghiệm (mỗi dòng một EXP: lệnh, seed, kết quả, kết luận) |
| [experiments/](experiments) | Bằng chứng từng thí nghiệm EXP-0001..0007 (`metrics.json`, báo cáo) |
| [best-configuration.json](best-configuration.json) | Cấu hình đang được chấp nhận và nguồn gốc |
| [rejected-approaches.md](rejected-approaches.md) | Phương án bị loại và lý do |
| [heldout-access.log](heldout-access.log) | Nhật ký mỗi lần đọc tập held-out (chỉ dùng một lần để đánh giá cuối) |
| [bench/](bench) | Bộ benchmark Monte-Carlo, mô hình ma trận đầy đủ độc lập, chỉ số |
| [candidates/](candidates) | Các bộ lọc ứng viên và nghiên cứu so sánh |
| [tools/](tools) | `tune_v2.py` (chọn tham số v2 → `config/params_v2.json`), `gate_sensitivity.py` |

```bash
.venv/bin/python research/bench/run_bench.py --filters v1,v2 --split valid --n 100 --out /tmp/bench
```
