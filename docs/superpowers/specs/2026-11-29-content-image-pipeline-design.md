# Đặc tả kiến trúc: Studio pipeline nội dung và tạo ảnh

- **Trạng thái:** Đã được người dùng duyệt
- **Ngày tạo:** 2026-11-29
- **Cập nhật:** 2026-12-01
- **Mục đích:** Đặc tả studio nội bộ chạy pipeline nội dung cố định, trên backend Python modular monolith.

## 1. Bối cảnh và mục tiêu

Xây dựng studio nhận brief, xử lý tuần tự qua các bước LLM và tạo ảnh, cho phép cấu hình và kiểm thử riêng từng bước trước khi chạy toàn pipeline. Pipeline có thứ tự cố định; developer mở rộng bằng cách đăng ký step mới, không dùng canvas nối node tự do.

Backend dùng **Python modular monolith** và **FastAPI**; model được gọi qua **LiteLLM Proxy** với cấu hình tập trung. UI nội bộ dùng **React/TypeScript**. `uv` quản lý môi trường và dependency Python.

## 2. Phạm vi

### Trong phạm vi studio nội bộ đầu tiên

- Xây dựng UI React/TypeScript dạng stepper theo pipeline cố định.
- Xây dựng API FastAPI và sequential pipeline executor trong modular monolith Python.
- Đăng ký step bằng type/version và schema input, output, cấu hình; UI dựng form từ metadata backend.
- Cho phép cấu hình step, chạy riêng một step, chạy toàn pipeline, xem input/output/trạng thái/lỗi và chạy lại từ step lỗi.
- Cho phép dùng output upstream đã lưu hoặc nhập đè input khi kiểm thử một step.
- Dùng SQLite lưu cấu hình pipeline, run và trạng thái step; lưu ảnh/file dạng artifacts trong filesystem local.
- Tích hợp model-backed steps qua LiteLLM Proxy alias `content-text` và `content-image`.
- Thiết lập test cho registry, executor, API và adapter.
- Giữ tài liệu kiến trúc đồng bộ với các quyết định được duyệt.

### Ngoài phạm vi studio đầu tiên

- Canvas nối node tự do, đổi thứ tự tùy ý, chu trình hoặc workflow do người dùng tự thiết kế.
- Cho người dùng upload/chạy Python hay code tùy ý trên server.
- Authentication, phân quyền, collaboration và chia sẻ workflow cho nhiều người dùng; chỉ thêm sau khi studio nội bộ được xác nhận.
- Queue/worker phân tán, tự phục hồi run sau restart, triển khai production hoặc hạ tầng nhiều service.
- Chốt mọi trường brief, prompt template, QA rule và định dạng output trước khi hợp đồng từng step được thống nhất.
- Bắt buộc dùng n8n/ComfyUI hoặc tách backend thành microservices.

## 3. Nguyên tắc thiết kế

1. **Modular monolith:** backend là một ứng dụng Python; module có ranh giới rõ, chưa tách service nghiệp vụ.
2. **Studio có đường ray cố định:** người dùng cấu hình và chạy step, không tự nối hay đổi thứ tự pipeline.
3. **Step registry có hợp đồng:** mỗi step có type/version, schema cấu hình và kiểu input/output; chỉ code đã đăng ký mới được thực thi.
4. **Backend là ranh giới tin cậy:** browser gọi FastAPI; không gọi trực tiếp XAH/LiteLLM và không nhận credential.
5. **Thực thi tuần tự:** lỗi dừng các step phía sau; giữ kết quả đã hoàn tất để kiểm tra và chạy lại.
6. **Artifacts tách khỏi JSON:** ảnh/file lớn lưu trong artifact store; dữ liệu step lưu reference và metadata.
7. **Mở rộng có kiểm soát:** developer thêm step vào registry và pipeline definition; không tạo cơ chế plugin chạy code tùy ý.

## 4. Kiến trúc mức cao

```mermaid
flowchart LR
    User[Operator] --> UI[React / TypeScript Studio]
    UI --> API[FastAPI]
    API --> App[Pipeline application]
    App --> Registry[Fixed pipeline and step registry]
    App --> DB[(SQLite)]
    App --> Artifacts[Local artifact store]
    App --> Adapters[LLM and image adapters]
    Adapters --> Proxy[LiteLLM Proxy]
    Proxy --> TextModel[XAH content-text]
    Proxy --> ImageModel[XAH content-image]
```

UI là web client riêng; backend FastAPI giữ pipeline definition, validation, credentials và execution. LiteLLM Proxy tiếp tục là service riêng. SQLite và local artifact store là lựa chọn cho studio nội bộ; việc chuyển sang storage/queue production chưa nằm trong phạm vi đầu tiên.

## 5. Cấu trúc code dự kiến

```text
pyproject.toml
uv.lock
.env.example
config/
  litellm_config.yaml
web/
  package.json
  src/
    features/studio/
src/
  content_pipeline/
    api/
    application/
      pipeline/
      steps/
    domain/
    adapters/
      llm/
      images/
      artifacts/
    infrastructure/
      persistence/
tests/
  unit/
  integration/
```

### Trách nhiệm module

- `web/`: studio React/TypeScript; render pipeline và form step từ metadata API, gửi lệnh chạy và hiển thị execution trace.
- `api/`: FastAPI routes cho pipeline metadata, cấu hình, execution và artifact access; không chứa logic điều phối.
- `application/pipeline/`: pipeline cố định, run lifecycle, sequential execution và rule dừng/tiếp tục.
- `application/steps/`: registry và định nghĩa step có version/schema; mỗi step gọi port cần thiết.
- `domain/`: kiểu dữ liệu pipeline, step, run và artifact; không phụ thuộc framework/provider.
- `adapters/llm/`, `adapters/images/`: gọi các alias LiteLLM Proxy theo hợp đồng step.
- `adapters/artifacts/` và `infrastructure/persistence/`: filesystem artifact store và SQLite implementation.
- `tests/unit/`, `tests/integration/`: kiểm thử module và ranh giới API/Proxy; test mặc định không gọi model trả phí.

## 6. Dependency và công cụ

### Backend

- Python 3.12+, FastAPI, Pydantic/Pydantic Settings, OpenAI Python SDK và `uv`.
- SQLite cho dữ liệu studio/run; thư viện persistence cụ thể được chốt trong implementation plan.

### Frontend

- React và TypeScript cho stepper, form cấu hình và execution trace.
- Package manager/build tooling frontend được chốt trong implementation plan; không dùng React Flow cho pipeline cố định.

### Development và test

- `pytest`, `ruff`, `mypy` cho backend.
- Frontend test/lint/build commands được xác định cùng scaffold UI.
- Test model mặc định dùng stub/local mock; live smoke test chạy riêng, có chủ đích.

Chỉ thêm dependency khi có module thực sự sử dụng.

## 7. Cấu hình và secrets

- `config/litellm_config.yaml` ánh xạ `content-text` → `openai/deepseek-v4.1-flash` và `content-image` → `openai/daongocson12022004/gpt-image-2` qua `https://api.xah.io/v1`.
- `XAH_API_KEY` là credential upstream; `LITELLM_PROXY_API_KEY` bảo vệ local Proxy. Cả hai chỉ được đọc từ environment, không đưa vào YAML/frontend.
- `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY` là cấu hình FastAPI dùng để gọi Proxy; `general_settings.master_key` của Proxy tham chiếu cùng key.
- `.env.example` chứa placeholder; `.env` thật bị ignore và chỉ được dùng ở local/server.
- Một request chat và một request ảnh đã smoke-test thành công qua Proxy; end-to-end pipeline ứng dụng chưa triển khai.

## 8. Hợp đồng workflow ở mức kiến trúc

Pipeline cố định là phiên bản có thứ tự do backend khai báo. Chuỗi dưới đây là ví dụ ban đầu để duyệt; hợp đồng input/output và prompt của từng bước còn mở:

```text
Input
→ Normalize brief (LLM)
→ Optimize input
→ Generate image prompts (LLM)
→ Image generation
→ QA/export
```

```mermaid
sequenceDiagram
    participant User as Operator
    participant UI as React/TypeScript Studio
    participant API as FastAPI
    participant Runner as Sequential executor
    participant Registry as Step registry
    participant DB as SQLite
    participant Files as Artifact store
    participant Proxy as LiteLLM Proxy

    User->>UI: Nhập brief / chỉnh cấu hình step
    UI->>API: Tạo run hoặc chạy riêng step
    API->>DB: Lưu run và config snapshot
    API->>Runner: Start với run_id
    loop Theo thứ tự pipeline cố định
        Runner->>Registry: Validate và chạy step với input/output
        opt Step gọi model
            Registry->>Proxy: Gọi alias content-text hoặc content-image
            Proxy-->>Registry: Model response / lỗi
        end
        opt Step sinh ảnh/file
            Registry->>Files: Lưu artifact
            Files-->>Registry: Artifact reference
        end
        Runner->>DB: Lưu status, JSON output và artifact refs
    end
    UI->>API: Đọc tiến độ bằng run_id
    API->>DB: Tải run và step state
    API-->>UI: Status, output, error và artifact refs
```

Mỗi step có `pending`, `running`, `succeeded`, `failed` hoặc `skipped`, cùng input, output, lỗi và timestamps. Chạy riêng step dùng output upstream hoặc input override có ghi nhận. Khi step lỗi, các step sau bị dừng; output đã thành công được giữ lại và operator có thể chạy lại từ step lỗi.

Runner tuần tự trong process và persist sau từng step. Restart có thể ngắt run đang chạy; tự động resume/retry sau restart không được đảm bảo. JSON chứa dữ liệu nhỏ; ảnh/file được lưu dưới dạng artifact và truy cập qua API, không đưa base64 hoặc filesystem path vào graph.

## 9. Lựa chọn công cụ

- **FastAPI/Pydantic:** API, validation và schema step cho backend Python.
- **React/TypeScript:** UI stepper nội bộ; không dùng canvas node tự do cho pipeline có thứ tự cố định.
- **LiteLLM Proxy:** quản lý alias, provider và routing model bằng YAML.
- **OpenAI Python SDK:** client backend gọi giao diện OpenAI-compatible của Proxy.
- **SQLite và local artifacts:** lưu cấu hình/run và ảnh/file cho studio nội bộ đầu tiên.
- **uv:** quản lý project Python, dependency và lockfile.
- **n8n/ComfyUI:** không phải runtime bắt buộc; có thể tích hợp sau nếu nhu cầu cụ thể chứng minh cần.

## 10. Tiêu chí chấp nhận studio đầu tiên

- Backend Python modular monolith và UI React/TypeScript giao tiếp qua FastAPI.
- UI hiển thị pipeline theo thứ tự backend khai báo; không cho user tự nối/reorder arbitrary.
- Step form được dựng từ metadata/schema backend; developer thêm step bằng registry và pipeline definition.
- Operator có thể cấu hình step, chạy một step với upstream output hoặc input override, và chạy toàn pipeline.
- UI hiển thị trạng thái, input/output, lỗi và artifact của từng step; lỗi dừng các step phía sau, output đã hoàn tất vẫn giữ.
- SQLite lưu pipeline config/run/step state; local artifact store lưu ảnh/file và API cung cấp artifact reference.
- Model-backed step chỉ gọi LiteLLM Proxy aliases; secrets không xuất hiện trong browser response.
- Có test backend và UI; test mặc định không gửi request tới model trả phí.
- Auth nhiều người dùng, queue bền vững, workflow canvas tự do và production deployment không thuộc acceptance của bản studio đầu.

## 11. Câu hỏi còn mở trước implementation

1. Các trường input và schema output cuối cùng cho từng step là gì?
2. “Optimize input” làm biến đổi dữ liệu nào, có tiêu chí kiểm tra/duyệt nào?
3. LLM tạo một hay nhiều image prompt; prompt và model parameters nào operator được phép sửa?
4. QA/export làm gì, output ảnh cần định dạng/kích thước/metadata nào?
5. Tiến độ UI dùng polling hay SSE; polling interval và cách hủy run là gì?
6. Khi process restart, run dở được đánh dấu interrupted hay cho operator resume từ step đã lưu?
7. Artifact lưu bao lâu, giới hạn dung lượng và cách dọn file cũ là gì?
8. UI frontend dùng package manager/build tool nào; đây sẽ được chốt trước scaffold implementation.

## 12. Rà soát bản cập nhật

- Đặc tả hiện mô tả studio nội bộ theo pipeline cố định; React Flow/canvas tự do không còn là hướng UI.
- Python/FastAPI modular monolith, React/TypeScript UI và LiteLLM Proxy được phân ranh giới.
- Step registry cho phép developer thêm step theo schema; UI không thực thi code tùy ý.
- SQLite, local artifacts và in-process sequential runner phản ánh lựa chọn ban đầu; run recovery sau restart được nêu rõ là câu hỏi mở.
- Hai XAH model aliases và server-side secret references khớp cấu hình hiện tại; live smoke requests đã chạy, end-to-end studio chưa có.
- Schema brief, prompt/QA contracts và frontend build tooling vẫn cần chốt trước implementation.
- **Bản cập nhật này chờ người dùng duyệt; chưa phải implementation plan.**

## Tài liệu tham khảo

- LiteLLM Proxy configuration: https://docs.litellm.ai/docs/proxy/configs
- LiteLLM Proxy client compatibility: https://docs.litellm.ai/docs/providers/openai_compatible
- uv projects and lockfile: https://docs.astral.sh/uv/guides/projects/
- FastAPI bigger applications and APIRouter: https://fastapi.tiangolo.com/tutorial/bigger-applications/
- Pydantic Settings dotenv: https://github.com/pydantic/pydantic-settings/blob/main/docs/index.md
