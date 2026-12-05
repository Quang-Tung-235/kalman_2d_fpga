# specs/ — đặc tả (Spec-Driven Development)

Dự án đi theo chuỗi **đặc tả → kế hoạch → hiện thực → kiểm chứng**. Mỗi bước có một file làm nguồn chuẩn:

| Bước | File | Vai trò |
|---|---|---|
| Đặc tả toán học | [mathematical-spec.md](mathematical-spec.md) | Thuật toán v2 hiện hành (MATH-xxx), giả thiết, các điểm chưa nhất quán đã biết |
| Đặc tả đánh giá | [benchmark-spec.md](benchmark-spec.md) | Chia tập dữ liệu, chỉ số, quy tắc chọn/hồi quy **đăng ký trước** khi có kết quả |
| Đặc tả yêu cầu v2 | [../docs/spec_v2.md](../docs/spec_v2.md) | Yêu cầu chức năng và giao diện của bản v2 |
| Kế hoạch thiết kế RTL | [../docs/rtl_notes_v2.md](../docs/rtl_notes_v2.md) | Hằng số, lịch FSM, số chu kỳ |
| Tham số | [../config/params_v2.json](../config/params_v2.json) | Giá trị tham số và mã hex FP32 dùng trong RTL |
| Hiện thực | `rtl/`, `fpga/de2i150/` | Verilog, project Quartus |
| Mô hình tham chiếu | `model/kalman_ref.py`, `model/kf_model_v2.py` | FP32 bit-exact và float64 |
| Kiểm chứng | `tb/`, [../verification/](../verification) | Testbench, cổng chất lượng GATE-xx, audit |
| Nghiên cứu | [../research/](../research) | Giả thuyết, thí nghiệm EXP-xxxx, phương án bị loại |

Một thay đổi thuật toán chỉ được chấp nhận khi đạt các điều kiện sau:
1. Có trong đặc tả.
2. Vượt quy tắc của `benchmark-spec.md` trên tập valid.
3. RTL khớp bit-exact với mô hình FP32 (`make test`).
4. Bằng chứng được ghi vào `research/experiment-registry.jsonl` và `verification/`.
