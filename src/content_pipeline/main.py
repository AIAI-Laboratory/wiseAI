import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from content_pipeline.adapters.artifacts.filesystem import FilesystemArtifactStore
from content_pipeline.adapters.images.client import LiteLLMImageClient
from content_pipeline.adapters.llm.client import LiteLLMProxyClient
from content_pipeline.adapters.research import WebSearchClient
from content_pipeline.api.artifacts import router as artifacts_router
from content_pipeline.api.conversations import ChatClient, ConversationService
from content_pipeline.api.conversations import router as conversations_router
from content_pipeline.api.dependencies import RunTaskCoordinator, StudioRuntime
from content_pipeline.api.health import router as health_router
from content_pipeline.api.image_generations import (
    conversation_router as conversation_images_router,
)
from content_pipeline.api.image_generations import (
    router as image_generations_router,
)
from content_pipeline.api.studio import router as studio_router
from content_pipeline.api.workflows import router as workflows_router
from content_pipeline.application.artifacts.service import ArtifactService
from content_pipeline.application.conversations.deletion import (
    ConversationDeletionService,
)
from content_pipeline.application.pipeline.executor import PipelineExecutor
from content_pipeline.application.pipeline.service import PipelineService
from content_pipeline.application.platform_config import PlatformConfigService
from content_pipeline.application.steps.definitions import build_default_registry
from content_pipeline.application.steps.implementations import (
    ImageClient,
    ResearchClient,
    StepImplementations,
    TextClient,
)
from content_pipeline.domain.platforms import PlatformCatalog
from content_pipeline.infrastructure.persistence.database import Database
from content_pipeline.infrastructure.persistence.repositories import (
    ArtifactRepository,
    PipelineConfigRepository,
    RunRepository,
)
from content_pipeline.settings import Settings, StudioSettings

logger = logging.getLogger(__name__)


def create_app(
    settings: StudioSettings | None = None,
    text_client: TextClient | None = None,
    image_client: ImageClient | None = None,
    research_client: ResearchClient | None = None,
    frontend_dist: Path | None = None,
) -> FastAPI:
    studio_settings = settings or StudioSettings()
    infrastructure_settings = Settings()
    database = Database(studio_settings.database_url)
    artifact_store = FilesystemArtifactStore(studio_settings.artifact_root)
    conversation_deletion_service = ConversationDeletionService(
        database, artifact_store
    )
    runs = RunRepository(database)
    artifact_repository = ArtifactRepository(database)
    # Model client construction validates credentials without sending provider requests.
    text = (
        text_client
        if text_client is not None
        else LiteLLMProxyClient.from_settings(infrastructure_settings)
    )
    images = (
        image_client
        if image_client is not None
        else LiteLLMImageClient.from_settings(infrastructure_settings)
    )
    research = (
        research_client
        if research_client is not None
        else WebSearchClient(infrastructure_settings.exa_api_key)
    )
    implementations = StepImplementations(text, images, artifact_store, research)
    registry = build_default_registry(implementations.executors())
    executor = PipelineExecutor(registry, runs, artifact_repository)
    platform_catalog = PlatformCatalog.load(Path(studio_settings.platform_config_path))
    platform_config = PlatformConfigService(platform_catalog)
    pipeline = PipelineService(
        executor,
        runs,
        PipelineConfigRepository(database),
        platform_config,
        artifact_writer=artifact_store,
        artifact_recorder=artifact_repository,
    )
    artifacts = ArtifactService(artifact_repository, artifact_store)
    coordinator = RunTaskCoordinator(pipeline)
    runtime = StudioRuntime(
        database,
        registry,
        artifact_store,
        pipeline,
        artifacts,
        coordinator,
        platform_config,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.studio_runtime = runtime
        try:
            await pipeline.mark_stale_runs_interrupted()
            try:
                await conversation_deletion_service.cleanup_pending_artifacts()
            except Exception:
                logger.exception("Pending artifact cleanup failed at startup")
            await app.state.conversation_service.mark_interrupted()
            yield
        finally:
            await coordinator.shutdown()
            await database.dispose()

    app = FastAPI(lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def request_validation_error_handler(
        _request: Request, error: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "loc": list(item["loc"]),
                "msg": item["msg"],
                "type": item["type"],
            }
            for item in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": details})

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "Authorization"],
    )
    app.state.studio_runtime = runtime
    app.state.llm_text_client = text
    app.state.llm_image_client = images
    app.state.platform_config = platform_config
    app.state.platform_catalog = platform_catalog
    app.state.conversation_service = ConversationService(
        database, cast(ChatClient, text)
    )
    app.state.conversation_deletion_service = conversation_deletion_service
    app.state.image_generation_client = images
    app.include_router(health_router)
    app.include_router(studio_router)
    app.include_router(artifacts_router)
    app.include_router(conversations_router)
    app.include_router(conversation_images_router)
    app.include_router(workflows_router)
    app.include_router(image_generations_router)

    static_root = (frontend_dist or Path.cwd() / "web" / "dist").resolve()
    index_file = static_root / "index.html"

    @app.get("/", include_in_schema=False, response_model=None)
    async def frontend_index() -> FileResponse | JSONResponse:
        if not index_file.is_file():
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        return FileResponse(index_file)

    @app.get("/{asset_path:path}", include_in_schema=False, response_model=None)
    async def frontend_asset(asset_path: str) -> FileResponse | JSONResponse:
        candidate = (static_root / asset_path).resolve()
        if not candidate.is_relative_to(static_root) or not candidate.is_file():
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        return FileResponse(candidate)

    return app


app = create_app()
