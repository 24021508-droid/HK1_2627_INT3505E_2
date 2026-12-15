# Lab 02 · Đóng gói UetShop SDK

SDK Python bọc hai endpoint của Lab 01. `pricing()` và `usage(cid, tier)` trả về `TypedDict`. Client gửi key bằng `Authorization: Bearer`, đặt timeout cho mỗi lượt gọi và thử lại với thời gian chờ 1, 2, 4 giây khi gặp `429` hoặc `5xx`. Các lỗi `4xx` khác được trả ngay dưới dạng `APIError` có `code`, `message` và `status`.

## Cài và gọi API

Từ `api_session_13`, khởi động [server Lab 01](../lab01/README.md) ở cổng 5001. Trong terminal khác tại `api_session_13`, cài SDK từ mã nguồn.

```powershell
.\.venv\Scripts\python.exe -m pip install '.\lab02[test]'
@'
from uetshop_sdk import APIError, UetShopClient

client = UetShopClient("sk_test_uetshop_c1")
try:
    print(client.pricing()["tiers"]["free"]["quota"])
    print(client.usage("c2")["cost_usd"])
except APIError as error:
    print(error.status, error.code, error.message)
finally:
    client.close()
'@ | .\.venv\Scripts\python.exe -
```

Kết quả là `10000` và `1.25`. Gọi `client.usage("c2", tier="invalid")` để thấy lỗi `400 invalid_tier`.

```powershell
.\.venv\Scripts\python.exe -m pytest -q lab02/tests
```
