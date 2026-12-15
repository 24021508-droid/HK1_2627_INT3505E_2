# Lab 01 · Pricing và usage

Hai endpoint dùng bảng giá `free`, `pro` và `ent` ở slide 13. Khi đổi giá hoặc quota trong `TIERS`, cập nhật `PRICING_VERSION` trong `app.py`. Hai response trả cùng `X-Pricing-Version` để client đối chiếu bảng giá với phí sử dụng.

## Chạy trên PowerShell

Từ thư mục `api_session_13`, dùng Python 3.12.

```powershell
if (!(Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r .\lab01\requirements.txt
.\.venv\Scripts\python.exe -m pytest -q lab01/tests
.\.venv\Scripts\python.exe -m lab01.app
```

Mở terminal thứ hai để gọi API.

```powershell
curl.exe -i http://127.0.0.1:5001/api/v1/pricing
curl.exe -i "http://127.0.0.1:5001/api/v1/usage/c1?tier=free"
curl.exe -i "http://127.0.0.1:5001/api/v1/usage/c2?tier=free"
```

- Pricing trả `200` với ba gói và `Cache-Control: public, max-age=60`.
- Usage đọc bộ đếm của từng khách từ SQLite và trả `Cache-Control: no-store`. `c1` dùng 8.000 lượt nên phí vượt quota là 0 USD. `c2` dùng 12.500 lượt nên phí vượt quota là `2.500 × 0,50 / 1.000 = 1,25 USD`.
- Quota `null` của gói `ent` là không giới hạn, nên phí vượt quota bằng 0. Tier lạ trả `400` và mã khách hàng lạ trả `404`.

Dữ liệu mẫu được tạo trong `lab01/instance/usage.sqlite3` ở lần chạy đầu. Có thể đặt `UETSHOP_USAGE_DB` để dùng một file SQLite khác.
