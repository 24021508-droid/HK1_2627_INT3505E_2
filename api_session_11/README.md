# Buổi 11 — Docker, bảo mật và giám sát API

| Bài | Nội dung | Kết quả |
| --- | --- | --- |
| [Lab 01](lab01/README.md) | Flask API, Dockerfile, GitHub Actions | Image gắn tag Git SHA và hai HTTP smoke test |
| [Lab 02](lab02/README.md) | Auth và CRUD theo Buổi 6, Talisman, Flask-Limiter, kiểm tra đầu vào | [Kết quả curl](lab02/curl-results.txt) |
| [Lab 03](lab03/README.md) | Prometheus scrape Flask, Grafana với bốn panel RED và một alert | [Dashboard PNG](lab03/dashboard.png), [kết quả xác minh](lab03/verification.txt) |

ZIP giữ cấu trúc của repo. Giải nén vào thư mục gốc repo để đặt cả `api_session_11/` và `.github/workflows/session11-lab01.yml` đúng vị trí. Workflow chạy khi push hoặc mở pull request có thay đổi liên quan, và có thể chạy thủ công qua GitHub Actions.
