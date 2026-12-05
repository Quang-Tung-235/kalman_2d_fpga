# verification/ — bằng chứng kiểm chứng

| Mục | Nội dung |
|---|---|
| [reports/quality-gates.json](reports/quality-gates.json) | Trạng thái các cổng chất lượng GATE-xx và bằng chứng |
| [rtl-audit/](rtl-audit) | Audit RTL: lint Verilator/Yosys (`lint.sh`), hợp đồng FP32 (`fp-contract.md`), log FP góc, NaN/Inf, hiệp phương sai, chồng lấn UART |
| [rtl-fix-0003/](rtl-fix-0003) | Bằng chứng của bản sửa ISSUE-001 (NaN/Inf, tràn bộ đếm gate): log trước/sau, testbench góc NIS |

Kiểm thử hồi quy chạy lại được bằng `make test` (CI chạy lệnh này mỗi lần push). Lint chạy bằng `make lint`.
Log trong thư mục này là bằng chứng của lần chạy được ghi. Script `*.sh` cũ có thể vẫn dùng đường dẫn của bố cục
lúc chạy; `rtl-audit/lint.sh` đã được cập nhật theo bố cục hiện tại.
