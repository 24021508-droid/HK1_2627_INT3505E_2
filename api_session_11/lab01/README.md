# Lab 01 — Docker và GitHub Actions

Workflow nằm tại `.github/workflows/session11-lab01.yml` ở gốc repo. Runner build image với tag là SHA đầy đủ của commit, chạy hai HTTP smoke test và lưu image vào artifact của lần chạy.

## Chạy trên PowerShell

Từ thư mục gốc repo:

```powershell
$sha = git rev-parse HEAD
docker build -t "flask-books:$sha" api_session_11/lab01
docker run --rm -p 127.0.0.1:8000:8000 "flask-books:$sha"
```

Từ terminal khác:

```powershell
curl.exe -fsS http://localhost:8000/health
curl.exe -fsS http://localhost:8000/api/v1/books
```
