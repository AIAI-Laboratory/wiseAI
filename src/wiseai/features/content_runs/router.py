import asyncio
import base64
import binascii
import logging
from datetime import UTC, datetime
from urllib.parse import urlsplit

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError

from wiseai.features.common import (
    ErrorResponse,
    provider_call,
    provider_error_responses,
    require_provider_key,
)
from wiseai.features.content_runs.schemas import (
    ContentRunResponse,
    Phase2Request,
    Phase3Request,
)
from wiseai.features.content_runs.store import MAX_IMAGE_BYTES, MAX_IMAGES, ContentBrief
from wiseai.features.content_runs.workflow import (
    COPY_SYSTEM_PROMPT,
    PLAN_SYSTEM_PROMPT,
    CreativePlan,
    creative_plan_prompt,
    final_copy_prompt,
    parse_creative_plan,
    parse_generated_copy,
)

logger = logging.getLogger("wiseai.api")


def safe_provider_url(url: str | None) -> str | None:
    if not url or len(url) > 2048:
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if (
        parsed.scheme == "https"
        and parsed.netloc
        and parsed.username is None
        and parsed.password is None
    ):
        return url
    return None


def create_router(settings, llm, search, images, content_runs, run_locks) -> APIRouter:
    router = APIRouter()

    def content_run_response(run_id: str, manifest: dict) -> ContentRunResponse:
        try:
            brief = content_runs.read_phase_json(run_id, 1, "normalized-brief.json")
            sources = content_runs.read_phase_json(run_id, 1, "sources.json")
            facts = content_runs.read_phase_json(run_id, 1, "facts.json")
            assets = content_runs.read_phase_json(run_id, 1, "asset-manifest.json")
            creative_plan = content_runs.read_phase_json(
                run_id, 2, "creative-plan.json"
            )
            generated_copy = content_runs.read_phase_json(
                run_id, 3, "generated-copy.json"
            )
            generated_images = content_runs.read_phase_json(
                run_id, 3, "generated-images.json"
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=500, detail="Stored content run is invalid."
            ) from exc
        if not isinstance(brief, dict):
            raise HTTPException(
                status_code=500, detail="Stored content run is invalid."
            )
        return ContentRunResponse(
            run_id=run_id,
            phase=manifest.get("phase", 1),
            status=manifest["status"],
            error_code=manifest.get("error_code"),
            created_at=manifest["created_at"],
            expires_at=manifest["expires_at"],
            warnings=manifest.get("warnings", []),
            phase_statuses=manifest.get("phase_statuses", {}),
            phase_metadata=manifest.get("phase_metadata", {}),
            caller_intent=manifest.get("caller_intent", {}),
            brief=brief,
            artifacts=manifest.get("artifacts", []),
            sources=sources if isinstance(sources, list) else [],
            facts=facts if isinstance(facts, list) else [],
            assets=assets if isinstance(assets, list) else [],
            creative_plan=creative_plan if isinstance(creative_plan, dict) else None,
            generated_copy=(
                generated_copy.get("platform_copies", [])
                if isinstance(generated_copy, dict)
                else []
            ),
            generated_images=(
                generated_images if isinstance(generated_images, list) else []
            ),
        )

    @router.post(
        "/api/v1/content-runs",
        response_model=ContentRunResponse,
        status_code=201,
        tags=["Quy trình nội dung"],
        summary="Giai đoạn 1: Nhập thông tin nội dung",
        description=(
            "Nhận bản mô tả và ảnh tải lên, lưu dữ liệu, rồi tìm trích đoạn web "
            "cho giai đoạn 1. URL do người dùng cung cấp không được truy cập."
        ),
        responses={
            413: {
                "model": ErrorResponse,
                "description": "Vượt quá giới hạn kích thước yêu cầu hoặc số ảnh.",
            },
            422: {
                "model": ErrorResponse,
                "description": "Bản mô tả hoặc ảnh tải lên không hợp lệ.",
            },
            502: {
                "model": ErrorResponse,
                "description": "Nhà cung cấp tìm kiếm không xử lý được yêu cầu.",
            },
            503: {
                "model": ErrorResponse,
                "description": "Chưa cấu hình nhà cung cấp tìm kiếm.",
            },
        },
    )
    async def create_content_run(
        http_request: Request,
        brief: str = Form(...),
        images: list[UploadFile] = File(default=[]),
    ) -> ContentRunResponse:
        if len(images) > MAX_IMAGES:
            raise HTTPException(
                status_code=413, detail="At most five images are allowed."
            )
        try:
            parsed_brief = ContentBrief.model_validate_json(brief)
        except ValidationError as exc:
            errors = [
                {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
                for error in exc.errors(include_url=False)
            ]
            raise HTTPException(status_code=422, detail=errors) from exc

        run_id, phase_dir, manifest = content_runs.create(parsed_brief)
        stored_assets = []
        try:
            require_provider_key(
                settings.search_api_key, "Web search", "SEARCH_API_KEY"
            )
            for upload in images:
                content = bytearray()
                while chunk := await upload.read(64 * 1024):
                    content.extend(chunk)
                    if len(content) > 10 * 1024 * 1024:
                        raise ValueError("Each image must be 10 MB or smaller.")
                stored_assets.append(
                    content_runs.save_upload(run_id, phase_dir, bytes(content))
                )
            query_parts = [parsed_brief.product_name, parsed_brief.objective]
            if parsed_brief.market:
                query_parts.append(parsed_brief.market)
            results = await provider_call(
                lambda: search.search(" ".join(query_parts), max_results=5),
                operation_name="content_run.search",
                request_id=http_request.state.request_id,
            )
            warnings_list = []
            if not results:
                warnings_list.append(
                    "No usable search sources were found; facts need review."
                )
            if parsed_brief.source_urls:
                warnings_list.append(
                    "User-provided URLs were recorded but not fetched."
                )
            warnings_list.append(
                "Search excerpts are unverified; review sources before using claims."
            )
            content_runs.finish(
                run_id,
                phase_dir,
                manifest,
                brief=parsed_brief,
                sources=results,
                assets=stored_assets,
                warnings_list=warnings_list,
                status="needs_review",
            )
        except HTTPException as exc:
            content_runs.mark_failed(run_id, phase_dir, manifest, stored_assets)
            if exc.status_code in {502, 503}:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail=exc.detail,
                    headers={"X-Content-Run-ID": run_id},
                ) from exc
            raise
        except ValueError as exc:
            content_runs.discard_assets(run_id, phase_dir, stored_assets)
            content_runs.mark_failed(run_id, phase_dir, manifest)
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            content_runs.mark_failed(run_id, phase_dir, manifest, stored_assets)
            logger.error(
                "content_run_failed request_id=%s run_id=%s error_type=%s",
                http_request.state.request_id,
                run_id,
                type(exc).__name__,
            )
            raise HTTPException(
                status_code=500, detail="Content run failed; the run was saved."
            ) from exc
        finally:
            for upload in images:
                await upload.close()

        return content_run_response(run_id, manifest)

    @router.post(
        "/api/v1/content-runs/{run_id}/phase-2",
        response_model=ContentRunResponse,
        tags=["Quy trình nội dung"],
        summary="Giai đoạn 2: Lập kế hoạch sáng tạo",
        description=(
            "Tạo kế hoạch cho từng nền tảng bằng mô hình văn bản. Cần xác nhận đã "
            "duyệt giai đoạn 1 và cho phép gọi mô hình."
        ),
        responses=provider_error_responses()
        | {
            409: {
                "model": ErrorResponse,
                "description": "Lượt xử lý chưa ở trạng thái phù hợp.",
            }
        },
    )
    async def prepare_creative_plan(
        run_id: str, payload: Phase2Request, http_request: Request
    ) -> ContentRunResponse:
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        run_lock = run_locks.setdefault(run_id, asyncio.Lock())
        async with run_lock:
            stored_run = content_runs.load(run_id)
            if stored_run is None:
                raise HTTPException(status_code=404, detail="Content run not found.")
            manifest, _ = stored_run
            if manifest.get("phase") != 1 or manifest.get("status") != "needs_review":
                raise HTTPException(
                    status_code=409,
                    detail="Phase 1 must be reviewed before Phase 2.",
                )
            brief_record = content_runs.read_phase_json(
                run_id, 1, "normalized-brief.json"
            )
            sources = content_runs.read_phase_json(run_id, 1, "sources.json")
            if not isinstance(brief_record, dict) or not isinstance(sources, list):
                raise HTTPException(
                    status_code=500, detail="Stored content run is invalid."
                )
            brief = ContentBrief.model_validate(brief_record)
            manifest.setdefault("caller_intent", {})["phase_2"] = {
                "phase_1_approved": payload.approve_phase_1,
                "text_model_authorized": payload.authorize_text_model,
                "recorded_at": datetime.now(UTC).isoformat(),
            }
            content_runs.update_phase_status(run_id, manifest, 2, "phase_2_running")
            try:
                response = await provider_call(
                    lambda: llm.ask(
                        creative_plan_prompt(brief, sources),
                        system_prompt=PLAN_SYSTEM_PROMPT,
                    ),
                    operation_name="content_run.phase_2",
                    request_id=http_request.state.request_id,
                )
                plan = parse_creative_plan(response, brief.platforms)
                required_risks = [
                    "No verified product facts were supplied.",
                    "No brand guide was supplied.",
                    "Platform export requirements are unverified.",
                ]
                plan.unresolved_risks = list(
                    dict.fromkeys([*plan.unresolved_risks, *required_risks])
                )[-25:]
                artifact = content_runs.write_phase_json(
                    run_id, 2, "creative-plan.json", plan.model_dump(mode="json")
                )
                manifest.setdefault("artifacts", []).append(artifact)
                manifest.setdefault("warnings", []).append(
                    "Creative plan is unverified and requires review."
                )
                manifest.setdefault("phase_metadata", {})["2"] = {
                    "generated_at": datetime.now(UTC).isoformat(),
                    "model": settings.llm_model,
                }
                content_runs.update_phase_status(run_id, manifest, 2, "needs_review")
            except HTTPException as exc:
                content_runs.update_phase_status(
                    run_id, manifest, 2, "failed", error_code="phase_2_failed"
                )
                raise HTTPException(
                    status_code=exc.status_code,
                    detail=exc.detail,
                    headers={"X-Content-Run-ID": run_id},
                ) from exc
            except ValueError as exc:
                content_runs.update_phase_status(
                    run_id, manifest, 2, "failed", error_code="phase_2_failed"
                )
                raise HTTPException(
                    status_code=502,
                    detail="The text provider returned an invalid creative plan.",
                    headers={"X-Content-Run-ID": run_id},
                ) from exc
            return content_run_response(run_id, manifest)

    @router.post(
        "/api/v1/content-runs/{run_id}/phase-3",
        response_model=ContentRunResponse,
        tags=["Quy trình nội dung"],
        summary="Giai đoạn 3: Tạo nội dung và ảnh",
        description=(
            "Tạo nội dung cho các nền tảng trong kế hoạch và chỉ tạo ảnh cho nền "
            "tảng đã chọn. Kết quả cần được người dùng kiểm tra."
        ),
        responses=provider_error_responses()
        | {
            409: {
                "model": ErrorResponse,
                "description": "Lượt xử lý chưa ở trạng thái phù hợp.",
            }
        },
    )
    async def generate_content(
        run_id: str, payload: Phase3Request, http_request: Request
    ) -> ContentRunResponse:
        require_provider_key(settings.llm_api_key, "Text model", "LLM_API_KEY")
        require_provider_key(
            settings.image_api_key or settings.llm_api_key,
            "Image model",
            "IMAGE_API_KEY or LLM_API_KEY",
        )
        run_lock = run_locks.setdefault(run_id, asyncio.Lock())
        async with run_lock:
            stored_run = content_runs.load(run_id)
            if stored_run is None:
                raise HTTPException(status_code=404, detail="Content run not found.")
            manifest, _ = stored_run
            if manifest.get("phase") != 2 or manifest.get("status") != "needs_review":
                raise HTTPException(
                    status_code=409,
                    detail="A Phase 2 plan must be reviewed before Phase 3.",
                )
            brief_record = content_runs.read_phase_json(
                run_id, 1, "normalized-brief.json"
            )
            plan_record = content_runs.read_phase_json(run_id, 2, "creative-plan.json")
            if not isinstance(brief_record, dict) or not isinstance(plan_record, dict):
                raise HTTPException(
                    status_code=500, detail="Stored content run is invalid."
                )
            brief = ContentBrief.model_validate(brief_record)
            try:
                plan = CreativePlan.model_validate(plan_record)
            except ValidationError as exc:
                raise HTTPException(
                    status_code=500, detail="Stored creative plan is invalid."
                ) from exc
            plan_platforms = [entry.platform for entry in plan.platform_plans]
            if any(name not in plan_platforms for name in payload.image_platforms):
                raise HTTPException(
                    status_code=422,
                    detail="Image platforms must be selected from the approved plan.",
                )
            manifest.setdefault("caller_intent", {})["phase_3"] = {
                "plan_approved": payload.approve_plan,
                "provider_calls_authorized": payload.authorize_provider_calls,
                "image_platforms": payload.image_platforms,
                "recorded_at": datetime.now(UTC).isoformat(),
            }
            content_runs.update_phase_status(run_id, manifest, 3, "phase_3_running")
            try:
                response = await provider_call(
                    lambda: llm.ask(
                        final_copy_prompt(brief, plan),
                        system_prompt=COPY_SYSTEM_PROMPT,
                    ),
                    operation_name="content_run.phase_3_copy",
                    request_id=http_request.state.request_id,
                )
                generated_copy = parse_generated_copy(response, plan_platforms)
            except (HTTPException, ValueError) as exc:
                content_runs.update_phase_status(
                    run_id, manifest, 3, "failed", error_code="phase_3_failed"
                )
                if isinstance(exc, HTTPException):
                    raise HTTPException(
                        status_code=exc.status_code,
                        detail=exc.detail,
                        headers={"X-Content-Run-ID": run_id},
                    ) from exc
                raise HTTPException(
                    status_code=502,
                    detail="The text provider returned invalid content.",
                    headers={"X-Content-Run-ID": run_id},
                ) from exc

            copy_artifact = content_runs.write_phase_json(
                run_id,
                3,
                "generated-copy.json",
                generated_copy.model_dump(mode="json"),
            )
            manifest.setdefault("phase_metadata", {})["3"] = {
                "generated_at": datetime.now(UTC).isoformat(),
                "model": settings.llm_model,
            }
            manifest.setdefault("artifacts", []).append(copy_artifact)
            images_artifact = content_runs.write_phase_json(
                run_id, 3, "generated-images.json", []
            )
            manifest["artifacts"].append(images_artifact)
            content_runs.write_manifest(run_id, manifest)
            phase_three_dir = content_runs.phase_directory(run_id, 3)
            plan_by_platform = {entry.platform: entry for entry in plan.platform_plans}
            image_records = []
            image_failed = False
            for platform in payload.image_platforms:
                image_plan = plan_by_platform[platform]
                try:
                    generated = await provider_call(
                        lambda: images.generate(image_plan.image_prompt),
                        operation_name="content_run.phase_3_image",
                        request_id=http_request.state.request_id,
                    )
                    record = {
                        "platform": platform,
                        "prompt": image_plan.image_prompt,
                        "revised_prompt": (
                            generated.revised_prompt[:1500]
                            if generated.revised_prompt
                            else None
                        ),
                        "generated_at": datetime.now(UTC).isoformat(),
                        "model": settings.image_model,
                    }
                    if generated.b64_json:
                        if len(generated.b64_json) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
                            raise ValueError("Generated image exceeds the 10 MB limit.")
                        image_bytes = base64.b64decode(
                            generated.b64_json, validate=True
                        )
                        record.update(
                            content_runs.save_generated_image(
                                run_id, phase_three_dir, image_bytes
                            )
                        )
                        record["status"] = "saved"
                        manifest["artifacts"].append(f"phase-3/{record['path']}")
                    elif provider_url := safe_provider_url(generated.url):
                        record.update(
                            status="provider_reference", provider_url=provider_url
                        )
                    else:
                        raise ValueError("Image provider returned no usable image.")
                except (HTTPException, ValueError, binascii.Error) as exc:
                    image_failed = True
                    record = {
                        "platform": platform,
                        "status": "failed",
                        "error_code": "image_generation_failed",
                    }
                    logger.warning(
                        "content_run_image_failed request_id=%s run_id=%s "
                        "platform=%s error_type=%s",
                        http_request.state.request_id,
                        run_id,
                        platform,
                        type(exc).__name__,
                    )
                image_records.append(record)
                content_runs.write_phase_json(
                    run_id, 3, "generated-images.json", image_records
                )
                if image_failed:
                    break

            if image_failed:
                manifest.setdefault("warnings", []).append(
                    "Some images failed; saved copy and image results were preserved."
                )
            manifest.setdefault("warnings", []).append(
                "Generated copy and images require human factual and visual review."
            )
            final_status = "partially_completed" if image_failed else "completed"
            content_runs.update_phase_status(run_id, manifest, 3, final_status)
            return content_run_response(run_id, manifest)

    @router.get(
        "/api/v1/content-runs/{run_id}/assets/{asset_id}",
        tags=["Quy trình nội dung"],
        summary="Tải ảnh đã lưu",
        description=("Tải ảnh đã tải lên hoặc ảnh được tạo và lưu trong lượt xử lý."),
        responses={404: {"model": ErrorResponse}},
    )
    async def download_content_asset(run_id: str, asset_id: str):
        stored_asset = content_runs.find_asset(run_id, asset_id)
        if stored_asset is None:
            raise HTTPException(status_code=404, detail="Content asset not found.")
        path, asset = stored_asset
        return FileResponse(
            path,
            media_type=asset["media_type"],
            filename=path.name,
        )

    @router.get(
        "/api/v1/content-runs/{run_id}",
        response_model=ContentRunResponse,
        tags=["Quy trình nội dung"],
        summary="Xem kết quả lượt xử lý",
        description=(
            "Trả về bản mô tả, trạng thái các giai đoạn, nguồn, tài nguyên và "
            "kết quả đã lưu."
        ),
    )
    async def get_content_run(run_id: str) -> ContentRunResponse:
        stored_run = content_runs.load(run_id)
        if stored_run is None:
            raise HTTPException(status_code=404, detail="Content run not found.")
        manifest, _ = stored_run
        return content_run_response(run_id, manifest)

    return router
