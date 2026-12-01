# Lab 03 — Prometheus và Grafana RED

`prometheus-flask-exporter` đo HTTP request và thời gian xử lý của Flask. Prometheus scrape `api:8000/metrics` mỗi 5 giây. Grafana tự nạp datasource, dashboard và rule qua provisioning.

## Chạy trên PowerShell

Từ thư mục `lab03`:

```powershell
docker compose up --build -d
docker compose ps
python traffic.py --seconds 180
```

- Kiểm tra target `flask-api` ở [Prometheus Targets](http://localhost:9090/targets). Target cần có trạng thái **UP**.
- Mở [Flask API · RED](http://localhost:3000/d/session11-red/flask-api-red). Dashboard có bốn panel gồm request/giây theo route, phần trăm HTTP 5xx, độ trễ p50 và độ trễ p95.
- Để kiểm tra alert, chạy `python traffic.py --seconds 120 --alert` và xem rule `Flask HTTP 5xx above 10%` trong Grafana Alerting (đăng nhập Grafana với tài khoản admin). Rule cảnh báo khi tỷ lệ HTTP 5xx trong cửa sổ một phút vượt 10% liên tục 30 giây.
- `dashboard.png` là ảnh dashboard Grafana trong lúc chạy traffic demo. Có thể tái tạo bằng cách mở dashboard ở chế độ kiosk (`?kiosk`) rồi chụp PNG sau khi các panel đã có dữ liệu.

Dừng stack bằng `docker compose down`. Dữ liệu Grafana và Prometheus nằm trong Docker volumes.
