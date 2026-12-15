# Lab 03 · Analytics middleware

Lab này gắn `before_request` và `after_request` vào Flask API của Lab 01. SQLAlchemy lưu thời điểm, phương thức, mẫu route, HTTP status, latency và mã khách hàng demo vào SQLite. Event chỉ chứa các lượt gọi API sản phẩm. Bearer key mẫu `sk_test_uetshop_c1`, `sk_test_uetshop_c2` và `sk_test_uetshop_c3` tương ứng ba mã khách hàng để đếm MAU.

## Chạy trên PowerShell

Từ thư mục `api_session_13`, dùng Python 3.12.

```powershell
if (!(Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r .\lab03\requirements.txt
.\.venv\Scripts\python.exe -m pytest -q lab03/tests
.\.venv\Scripts\python.exe -m lab03.app
```

Trong terminal thứ hai, gọi hai endpoint thực rồi đọc metrics.

```powershell
$base = 'http://127.0.0.1:5003'
curl.exe -sS -H 'Authorization: Bearer sk_test_uetshop_c1' "$base/api/v1/pricing"
curl.exe -sS -H 'Authorization: Bearer sk_test_uetshop_c2' "$base/api/v1/usage/c2"
curl.exe -sS "$base/health"
curl.exe -sS "$base/api/v1/admin/metrics"
```

Với DB mới, kết quả metrics có `today_calls: 2`, `calls_30d: 2` và `api_mau_30d: 2`. `avg_latency_ms_30d` là độ trễ trung bình theo mili giây, đo đến khi Flask tạo phản hồi.

`today_calls` tính từ 00:00 giờ Việt Nam. `api_mau_30d` đếm các mã khách hàng đã nhận diện có ít nhất một lượt gọi trong 30 ngày gần nhất. File mặc định là `lab03/instance/analytics.sqlite3`, có thể đổi qua `UETSHOP_ANALYTICS_DB`. SDK Lab 02 cũng gọi được server này khi đặt `base="http://127.0.0.1:5003"`.
