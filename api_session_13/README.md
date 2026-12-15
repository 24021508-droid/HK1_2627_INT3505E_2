# Buổi 13 · StockExpiry API

API quản lý hạn dùng theo lô, lưu SQLite và trả danh sách theo hạn gần nhất. [Business plan (PDF)](business_plan.pdf)

[Lab 01 · Pricing và usage](lab01/README.md) · [Lab 02 · Python SDK](lab02/README.md) · [Lab 03 · Analytics](lab03/README.md)

## Chạy và kiểm thử trên PowerShell

Dùng Python 3.12 và chạy từ thư mục gốc của repo.

```powershell
cd api_session_13
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
$env:STOCKEXPIRY_API_KEYS = '{"demo":"demo-stock-key"}'
$env:STOCKEXPIRY_ADMIN_KEY = 'demo-admin-key'
.\.venv\Scripts\python.exe app.py
```

## Thử bằng curl

Mở terminal thứ hai khi Flask đang chạy.

```powershell
$base = 'http://127.0.0.1:5000/api/v1'
$key = 'X-API-Key: demo-stock-key'
'{"location_code":"HN1","sku":"MILK","lot_code":"L01","expires_on":"2030-12-18","quantity_received":24}' |
  curl.exe -i -H $key -H 'Content-Type: application/json' --data-binary '@-' "$base/batches"
curl.exe -i -H $key "$base/batches?status=due_soon&as_of=2030-12-15"
curl.exe -i -H $key "$base/batches/<id>?as_of=2030-12-15" # Thay <id> bằng ID vừa tạo
curl.exe -i -H 'X-API-Key: demo-admin-key' "$base/admin/metrics"
```

POST trả `201` và `Location`. GET danh sách trả `200` với lô vừa tạo khi dùng cơ sở dữ liệu mới (`id` và `created_at` do server tạo).

```json
{"data":[{"id":"<uuid>","location_code":"HN1","sku":"MILK","lot_code":"L01",
 "expires_on":"2030-12-18","quantity_received":24,"created_at":"<UTC timestamp>",
 "days_to_expiry":3,"status":"due_soon"}],"meta":{"as_of":"2030-12-15","next_offset":null}}
```

GET theo ID trả đúng lô đó. Metrics trả `requests_30d: 3` sau ba lượt gọi lô trên cơ sở dữ liệu mới, kèm số call theo mã HTTP và latency trung bình theo endpoint.

Sai hoặc thiếu key trả `401`, trùng lô trả `409`, hết hạn mức trả `429`. Header `X-RateLimit-Remaining` báo số lượt còn lại (mặc định 60/phút mỗi tài khoản, bộ đếm ở RAM). SQLite mặc định tại `instance/stockexpiry.sqlite3`.
