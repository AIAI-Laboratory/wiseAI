from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from content_pipeline.api.dependencies import StudioRuntime, get_runtime
from content_pipeline.application.artifacts.service import ArtifactNotFoundError

router = APIRouter(prefix="/studio/artifacts", tags=["artifacts"])


@router.get("/{artifact_id}")
async def get_artifact(
    artifact_id: str, runtime: Annotated[StudioRuntime, Depends(get_runtime)]
) -> StreamingResponse:
    try:
        stream, media_type = await runtime.artifacts.open(artifact_id)
    except ArtifactNotFoundError as error:
        raise HTTPException(status_code=404, detail="Artifact not found") from error
    return StreamingResponse(
        stream,
        media_type=media_type,
        background=BackgroundTask(stream.close),
    )
