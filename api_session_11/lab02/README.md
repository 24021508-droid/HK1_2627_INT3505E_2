# Lab 02 — Bảo vệ API Social Network

Buổi 6 trong repo gồm `openapi.yaml` và `SecurityAudit.md`. Lab triển khai ba endpoint của đặc tả (`POST /auth/login`, `POST /auth/refresh`, `GET /posts/{id}`) và thêm `GET/POST /posts`, `PUT/DELETE /posts/{id}`. JWT có hạn 15 phút, refresh token được xoay sau mỗi lần dùng, và mỗi tài khoản chỉ thao tác bài viết của chính mình. Dữ liệu demo lưu trong RAM.

## Chạy trên PowerShell

Từ thư mục `lab02`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:LAB_PASSWORD = 'Session11-demo-pass!'
.\.venv\Scripts\python.exe app.py
```

Từ terminal khác tại cùng thư mục, sau khi API vừa khởi động:

```powershell
$env:LAB_PASSWORD = 'Session11-demo-pass!'
.\verify.ps1
```

Script dùng `curl.exe -k` cho chứng chỉ HTTPS tự ký trên loopback. Bốn kết quả cần có là **401** khi thiếu JWT, các header **HSTS/CSP/X-Content-Type-Options** từ Talisman, **400** khi nội dung trống và **429** ở lần đăng nhập thứ sáu trong một phút. Script cũng kiểm tra xoay refresh token và toàn bộ CRUD. Khởi động lại API trước khi chạy lại nếu bộ đếm giới hạn vẫn còn hiệu lực.
