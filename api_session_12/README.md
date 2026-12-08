# Bài tập về nhà Buổi 12: Phân tích Public API — Design Patterns & Anti-Patterns

## 1. Giới thiệu API được phân tích

- **Tên API:** GitHub REST API
- **Nhà cung cấp:** GitHub (Microsoft)
- **Base URL:** `https://api.github.com`
- **Kiến trúc & định dạng:** RESTful HTTP API, dữ liệu trao đổi dạng JSON (`application/vnd.github+json`)
- **Tài liệu chính thức:** https://docs.github.com/en/rest

**Lý do lựa chọn:** GitHub REST API là một trong những Public API lớn, phổ biến và lâu đời nhất thế giới. Nó áp dụng rất nhiều **API Design Patterns** chuẩn mực cho hệ thống quy mô lớn, đồng thời cũng bộc lộ một số **Anti-Patterns** điển hình do tính lịch sử (backward compatibility) và giới hạn của mô hình REST truyền thống.

---

## 2. Các API Design Patterns được áp dụng

### 2.1. Resource-Oriented Design & Nested Sub-resources
- **Mô tả:** Thiết kế URI xoay quanh **danh từ (tài nguyên)** ở dạng số nhiều, thể hiện rõ quan hệ phân cấp cha–con và sử dụng đúng HTTP method (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`) để biểu diễn hành động.
- **Cách GitHub áp dụng:**
  - `GET /users/{username}/repos` — lấy danh sách repository của một user.
  - `GET /repos/{owner}/{repo}/issues` — lấy danh sách issue thuộc một repository.
  - `POST /repos/{owner}/{repo}/issues/{issue_number}/comments` — tạo bình luận mới cho một issue cụ thể.
  - `PATCH /repos/{owner}/{repo}/issues/{issue_number}` — cập nhật một phần thông tin issue.
- **Lợi ích:** URL trực quan, dễ đoán, nhất quán và tự mô tả cấu trúc miền nghiệp vụ.

### 2.2. API Versioning (Header-based & Date-based Versioning)
- **Mô tả:** Quản lý phiên bản API nhằm đảm bảo khả năng tiến hóa mà không phá vỡ (breaking changes) các client cũ.
- **Cách GitHub áp dụng:** Thay vì đặt version cố định vào URL (`/v1/`, `/v2/`), GitHub dùng **header theo ngày phát hành** kết hợp với custom media type:
  ```http
  GET /repos/octocat/Hello-World HTTP/1.1
  Host: api.github.com
  Accept: application/vnd.github+json
  X-GitHub-Api-Version: 2022-11-28
  ```
- **Lợi ích:** Giữ URI sạch và ổn định lâu dài; client chủ động nâng cấp phiên bản theo mốc ngày rõ ràng.

### 2.3. Pagination Pattern (Link Header — RFC 8288)
- **Mô tả:** Chia nhỏ tập kết quả lớn thành nhiều trang để giảm tải cho server, giảm độ trễ và tiết kiệm băng thông.
- **Cách GitHub áp dụng:** Hỗ trợ tham số `per_page` (tối đa 100), `page` (hoặc cursor `since` / `before` / `after`) và trả về điều hướng trang trong HTTP Header `Link`:
  ```http
  Link: <https://api.github.com/repositories/1296269/issues?page=2>; rel="next",
        <https://api.github.com/repositories/1296269/issues?page=50>; rel="last"
  ```
- **Lợi ích:** Tách biệt siêu dữ liệu phân trang (metadata) khỏi payload dữ liệu chính; client không cần tự ghép URL trang tiếp theo.

### 2.4. Rate Limiting & Throttling
- **Mô tả:** Giới hạn số lượng request trong một khoảng thời gian để bảo vệ hệ thống khỏi quá tải, lạm dụng hoặc tấn công DDoS, đồng thời minh bạch hạn mức cho client.
- **Cách GitHub áp dụng:** Mọi response đều đính kèm các header thông báo hạn mức hiện tại (ví dụ: 60 req/giờ cho unauthenticated, 5.000 req/giờ cho authenticated):
  ```http
  X-RateLimit-Limit: 5000
  X-RateLimit-Remaining: 4998
  X-RateLimit-Used: 2
  X-RateLimit-Reset: 1733648400
  X-RateLimit-Resource: core
  ```
- **Lợi ích:** Client có thể chủ động điều tiết tốc độ gọi API (backoff/throttling) trước khi bị chặn.

### 2.5. Conditional Requests & Caching (ETag / Last-Modified)
- **Mô tả:** Cho phép client kiểm tra xem tài nguyên có thay đổi hay không trước khi tải lại toàn bộ dữ liệu.
- **Cách GitHub áp dụng:**
  - Lần gọi đầu tiên server trả về `ETag: "644b5b0155e6404a9cc4bd9d8b1ae730"`.
  - Lần gọi sau client gửi kèm `If-None-Match: "644b5b0155e6404a9cc4bd9d8b1ae730"`.
  - Nếu dữ liệu chưa thay đổi, server trả về `304 Not Modified` với body rỗng — và đặc biệt **không tính vào hạn mức Rate Limit**.
- **Lợi ích:** Tiết kiệm băng thông, giảm tải CPU/DB phía server và giúp client tối ưu quota.

### 2.6. HATEOAS (Hypermedia as the Engine of Application State)
- **Mô tả:** Response không chỉ chứa dữ liệu mà còn nhúng các liên kết (URL) dẫn tới các tài nguyên hoặc thao tác liên quan.
- **Cách GitHub áp dụng:** Khi gọi `GET /repos/octocat/Hello-World`, JSON trả về các đường dẫn liên quan:
  ```json
  {
    "id": 1296269,
    "name": "Hello-World",
    "url": "https://api.github.com/repos/octocat/Hello-World",
    "html_url": "https://github.com/octocat/Hello-World",
    "issues_url": "https://api.github.com/repos/octocat/Hello-World/issues{/number}",
    "pulls_url": "https://api.github.com/repos/octocat/Hello-World/pulls{/number}",
    "commits_url": "https://api.github.com/repos/octocat/Hello-World/commits{/sha}"
  }
  ```
- **Lợi ích:** Giảm sự phụ thuộc cứng (hard-coding URL) giữa client và server, tăng khả năng tự khám phá API (discoverability).

### 2.7. Filtering, Sorting & Dedicated Search Endpoint
- **Mô tả:** Cho phép client lọc và sắp xếp dữ liệu ngay từ phía server thông qua query parameters.
- **Cách GitHub áp dụng:**
  - Lọc và sắp xếp trên collection: `GET /repos/{owner}/{repo}/issues?state=open&labels=bug&sort=updated&direction=desc`
  - Tách riêng endpoint tìm kiếm phức tạp: `GET /search/repositories?q=language:python+stars:>1000&sort=stars&order=desc`
- **Lợi ích:** Giảm lượng dữ liệu truyền tải và tránh việc client phải tải toàn bộ dữ liệu về mới lọc.

### 2.8. Webhook / Event-Driven Pattern
- **Mô tả:** Thay vì để client polling liên tục, server chủ động đẩy sự kiện (HTTP POST) tới endpoint đăng ký của client khi có thay đổi (push code, mở PR, tạo issue...).
- **Cách GitHub áp dụng:** Gửi payload sự kiện kèm các header bảo mật và định danh:
  - `X-GitHub-Event`: loại sự kiện (ví dụ `push`, `pull_request`).
  - `X-GitHub-Delivery`: UUID duy nhất cho mỗi lần gửi (hỗ trợ client xử lý **Idempotency**).
  - `X-Hub-Signature-256`: chữ ký HMAC-SHA256 giúp client xác thực nguồn gửi hợp lệ.
- **Lợi ích:** Cập nhật theo thời gian thực, tiết kiệm tài nguyên hơn nhiều so với polling.

### 2.9. Authentication & Fine-Grained Authorization
- **Mô tả:** Tách biệt xác thực (Authentication) và phân quyền tối thiểu (Least Privilege Authorization).
- **Cách GitHub áp dụng:** Sử dụng `Authorization: Bearer <token>` với OAuth 2.0, GitHub Apps và Fine-grained Personal Access Tokens (PAT), cho phép giới hạn quyền đến từng repository và từng loại tài nguyên (read-only / read-write).

---

## 3. Các Anti-Patterns được phát hiện

Dù được thiết kế rất bài bản, GitHub REST API vẫn tồn tại những **Anti-Patterns** đáng chú ý sau:

### 3.1. Over-fetching (Fat Payload / Response Bloat) & Under-fetching (Chatty API)
- **Biểu hiện thực tế:**
  - **Over-fetching:** Khi gọi `GET /repos/octocat/Hello-World`, API trả về hơn **80–100 trường dữ liệu** (khoảng 5–6 KB JSON), trong đó hàng chục trường là các URL template ít dùng như `git_blobs_url`, `trees_url`, `merges_url`, `archive_url`... ngay cả khi client chỉ cần `name` và `stargazers_count`. API **không hỗ trợ Sparse Fieldsets** (ví dụ `?fields=id,name,stargazers_count`).
  - **Under-fetching (N+1 Requests):** Để hiển thị danh sách 20 issue kèm thông tin chi tiết (bio, công ty, số follower) của từng tác giả và bình luận mới nhất, client phải gọi 1 request lấy danh sách issue, sau đó gọi thêm hàng chục request con tới `/users/{username}` và `/issues/{id}/comments`.
- **Hậu quả:**
  - Lãng phí băng thông mạng (đặc biệt trên thiết bị di động).
  - Tăng độ trễ tổng thể (latency) và nhanh chóng cạn kiệt Rate Limit.
- **Hướng khắc phục:**
  - Hỗ trợ **Sparse Fieldsets** (`?fields=...`) hoặc **Field Expansion** (`?expand=author,comments`) theo chuẩn JSON:API / Stripe API.
  - Thực tế, chính anti-pattern này là lý do lớn khiến GitHub phải xây dựng và giới thiệu **GitHub GraphQL API (v4)** để client tự chọn đúng trường dữ liệu cần thiết trong 1 request.

### 3.2. Misuse of HTTP Status Codes (Lạm dụng / Mơ hồ mã trạng thái HTTP)
- **Biểu hiện thực tế:**
  1. **Trả về `403 Forbidden` cho lỗi vượt quá Rate Limit:** Ở nhiều endpoint và trường hợp primary/secondary rate limit, GitHub trả về `403 Forbidden` (kèm body `"API rate limit exceeded"`) thay vì chuẩn `429 Too Many Requests` (RFC 6585).
  2. **Dùng HTTP Status Code như giá trị Boolean:** Endpoint `GET /user/starred/{owner}/{repo}` trả về:
     - `204 No Content` nếu user **đã star** repo.
     - `404 Not Found` nếu user **chưa star** repo.
- **Hậu quả:**
  - Với `403` cho rate limit: Client và các thư viện retry tự động không phân biệt được đâu là lỗi *thiếu quyền truy cập thật sự* và đâu là lỗi *bị giới hạn tần suất*, buộc phải viết logic parse thêm header `X-RateLimit-Remaining: 0` hoặc chuỗi message trong body.
  - Với `404` cho boolean `false`: Các công cụ giám sát (monitoring/observability như Prometheus, Sentry, API Gateway) dễ ghi nhận nhầm hàng loạt `404` là lỗi hệ thống hoặc đường dẫn hỏng.
- **Hướng khắc phục:**
  - Luôn dùng `429 Too Many Requests` kèm header `Retry-After` cho mọi tình huống throttling/rate limit.
  - Trả về `200 OK` kèm JSON rõ nghĩa như `{"starred": false}` thay vì dùng `404` để biểu diễn trạng thái logic `false`.
  - Chuẩn hóa cấu trúc lỗi theo **RFC 9457 (Problem Details for HTTP APIs)**.

### 3.3. RPC-Style / Action-Oriented Endpoints lẫn trong REST
- **Biểu hiện thực tế:** Một số endpoint đưa trực tiếp **động từ (hành động)** vào URL thay vì mô hình hóa thành tài nguyên:
  - `PUT /repos/{owner}/{repo}/pulls/{pull_number}/merge`
  - `POST /repos/{owner}/{repo}/dispatches`
  - `POST /repos/{owner}/{repo}/merges`
  - `POST /repos/{owner}/{repo}/actions/workflows/{workflow_id}/dispatches`
- **Hậu quả:** Phá vỡ tính nhất quán của thiết kế Resource-Oriented REST; lập trình viên khó đoán phương thức HTTP phù hợp (ví dụ: tại sao merge PR lại dùng `PUT` trong khi merge branch lại dùng `POST`?).
- **Hướng khắc phục:**
  - Hoặc chuyển thành cập nhật trạng thái tài nguyên (`PATCH /pulls/{id}` với `{"state": "merged"}`), hoặc nếu buộc phải dùng custom action thì áp dụng một quy ước thống nhất toàn hệ thống (như **Google AIP-136**: dùng `POST` với dấu hai chấm `POST /pulls/{id}:merge`).

### 3.4. Inconsistent Pagination Strategy (Thiếu nhất quán trong cơ chế phân trang)
- **Biểu hiện thực tế:**
  - Đa số endpoint dùng **Page/Offset-based** (`?page=2&per_page=30`).
  - Một số endpoint khác lại dùng **Cursor/ID-based** (`GET /repositories?since=364`, `GET /users?since=135`).
  - Các endpoint `/search/*` giới hạn cứng chỉ trả về tối đa **1.000 kết quả đầu tiên**, dù `total_count` lớn hơn rất nhiều.
- **Hậu quả:** Client không thể tái sử dụng một bộ phân trang chung cho toàn bộ API; với dữ liệu thay đổi liên tục (như issues/events), page-based pagination dễ gây trùng lặp hoặc bỏ sót bản ghi giữa các trang.
- **Hướng khắc phục:** Chuẩn hóa sang **Cursor-based Pagination** (sử dụng opaque cursor `next_cursor` / `prev_cursor`) cho tất cả các tập dữ liệu lớn và thường xuyên biến động.

---

## 4. Bảng tổng hợp đánh giá

| Hạng mục | Tên Pattern / Anti-Pattern | Mức độ / Đánh giá |
| :--- | :--- | :--- |
| **Pattern** | Resource-Oriented Design & Nested Resources | Tốt — URL trực quan, rõ quan hệ tài nguyên |
| **Pattern** | Header/Date-based Versioning (`X-GitHub-Api-Version`) | Rất tốt — giữ URL ổn định, dễ kiểm soát breaking changes |
| **Pattern** | Pagination qua `Link` Header (RFC 8288) | Tốt — chuẩn HTTP, tách metadata khỏi body |
| **Pattern** | Rate Limiting Headers (`X-RateLimit-*`) | Rất tốt — minh bạch quota cho client |
| **Pattern** | Conditional Requests (`ETag` / `304 Not Modified`) | Rất tốt — tối ưu hiệu năng và không tốn rate limit |
| **Pattern** | HATEOAS (Hypermedia Links) | Tốt — tăng khả năng khám phá API (nhưng cũng góp phần gây payload phình to) |
| **Pattern** | Webhooks (HMAC-SHA256 + Delivery ID) | Rất tốt — bảo mật cao, hỗ trợ idempotency |
| **Anti-Pattern** | **Over-fetching & Under-fetching (Fat Payload / N+1)** | Ảnh hưởng lớn — tốn băng thông, sinh nhiều request thừa |
| **Anti-Pattern** | **HTTP Status Code Misuse (`403` cho Rate Limit, `404` cho boolean)** | Ảnh hưởng trung bình–cao — gây nhầm lẫn cho client và monitoring |
| **Anti-Pattern** | **RPC-style Endpoints lẫn trong REST (`PUT .../merge`)** | Ảnh hưởng trung bình — giảm tính nhất quán khi học và tích hợp API |
| **Anti-Pattern** | **Inconsistent Pagination (trộn `page` và `since`)** | Ảnh hưởng trung bình — khó viết SDK/client tổng quát |

---

## 5. Kết luận & Bài học rút ra

1. **Không có Public API nào hoàn hảo tuyệt đối:** Ngay cả một API chuẩn mực như GitHub REST API cũng phải đánh đổi giữa sự thuần túy về mặt kiến trúc (REST purity) và khả năng tương thích ngược (backward compatibility) sau nhiều năm phát triển.
2. **Pattern tốt nếu dùng quá mức có thể tạo ra Anti-Pattern:** Việc nhúng quá nhiều đường dẫn HATEOAS vào mọi object repository là một ví dụ điển hình dẫn đến *Over-fetching / Response Bloat*.
3. **Thiết kế API cần nhất quán ngay từ đầu:** Các quy chuẩn về mã lỗi HTTP (RFC 9110, RFC 6585, RFC 9457), cơ chế phân trang (Cursor-based), và cho phép chọn trường dữ liệu (Sparse Fieldsets) nên được thống nhất ngay từ giai đoạn thiết kế (API-First) để tránh nợ kỹ thuật về sau.

---

## 6. Tài liệu tham khảo

1. GitHub REST API Documentation — https://docs.github.com/en/rest
2. GitHub REST API Best Practices & Rate Limits — https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
3. RFC 9110 — HTTP Semantics (Status Codes, Conditional Requests, Caching)
4. RFC 6585 — Additional HTTP Status Codes (`429 Too Many Requests`)
5. RFC 8288 — Web Linking (`Link` Header for Pagination)
6. RFC 9457 — Problem Details for HTTP APIs
