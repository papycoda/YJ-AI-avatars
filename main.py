import io
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from config import Settings, get_settings
from database import (
    AvatarAlreadyExistsError,
    AvatarNotFoundError,
    AvatarStore,
    build_avatar_store,
)
from model import AvatarList, AvatarMetadata, HealthResponse

SAFE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
EXTENSION_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
}
FORMAT_CONTENT_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
}
PROJECT_ROOT = Path(__file__).resolve().parent
UI_ROOT = PROJECT_ROOT / "static" / "app"


def validate_filename(filename: str) -> str:
    if not SAFE_FILENAME.fullmatch(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename may contain only letters, numbers, dots, underscores, and hyphens",
        )
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in EXTENSION_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only JPEG and PNG files are accepted",
        )
    return filename


async def read_validated_image(
    upload: UploadFile,
    settings: Settings,
    *,
    target_filename: str | None = None,
) -> tuple[str, str, bytes]:
    filename = validate_filename(target_filename or upload.filename or "")
    if upload.content_type not in FORMAT_CONTENT_TYPES.values():
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Content-Type must be image/jpeg or image/png",
        )

    data = await upload.read(settings.max_upload_bytes + 1)
    await upload.close()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds the {settings.max_upload_bytes}-byte upload limit",
        )
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image is empty")

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            detected_format = image.format
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Uploaded bytes are not a valid JPEG or PNG image",
        ) from exc

    expected_format = EXTENSION_FORMATS["." + filename.rsplit(".", 1)[-1].lower()]
    if detected_format != expected_format:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File extension does not match detected {detected_format or 'unknown'} format",
        )
    detected_content_type = FORMAT_CONTENT_TYPES[detected_format]
    if upload.content_type != detected_content_type:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Declared Content-Type does not match the uploaded image",
        )
    return filename, detected_content_type, data


def create_app(
    settings_override: Settings | None = None,
    store_override: AvatarStore | None = None,
) -> FastAPI:
    settings = settings_override or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = store_override or build_avatar_store(settings)
        await store.prepare()
        app.state.avatar_store = store
        try:
            yield
        finally:
            await store.close()

    application = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description=(
            "Avatar image storage API; ML generation is provided by the separate pipeline CLI."
        ),
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.parsed_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )
    application.mount("/ui", StaticFiles(directory=UI_ROOT), name="ui")

    def get_store(request: Request) -> AvatarStore:
        return request.app.state.avatar_store

    @application.get("/", include_in_schema=False)
    async def avatar_studio() -> FileResponse:
        return FileResponse(UI_ROOT / "index.html")

    @application.get("/health", response_model=HealthResponse)
    async def health(store: Annotated[AvatarStore, Depends(get_store)]) -> HealthResponse:
        try:
            healthy = await store.ping()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Storage backend is unavailable",
            ) from exc
        if not healthy:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Storage backend is unavailable",
            )
        return HealthResponse(status="ok", storage_backend=settings.storage_backend)

    @application.post(
        "/pictures/",
        response_model=AvatarMetadata,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_picture(
        picture: Annotated[UploadFile, File(...)],
        store: Annotated[AvatarStore, Depends(get_store)],
    ) -> AvatarMetadata:
        filename, content_type, data = await read_validated_image(picture, settings)
        try:
            return await store.create(filename, content_type, data)
        except AvatarAlreadyExistsError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Picture already exists",
            ) from exc

    @application.get("/pictures/", response_model=AvatarList)
    async def read_all_pictures(
        store: Annotated[AvatarStore, Depends(get_store)],
    ) -> AvatarList:
        return AvatarList(items=await store.list())

    @application.get("/pictures/{filename}")
    async def read_picture(
        filename: str,
        store: Annotated[AvatarStore, Depends(get_store)],
    ) -> Response:
        validate_filename(filename)
        avatar = await store.get(filename)
        if avatar is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Picture not found")
        return Response(
            content=avatar.data,
            media_type=avatar.metadata.content_type,
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    @application.put("/pictures/{filename}", response_model=AvatarMetadata)
    async def update_picture(
        filename: str,
        picture: Annotated[UploadFile, File(...)],
        store: Annotated[AvatarStore, Depends(get_store)],
    ) -> AvatarMetadata:
        filename, content_type, data = await read_validated_image(
            picture,
            settings,
            target_filename=filename,
        )
        try:
            return await store.update(filename, content_type, data)
        except AvatarNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Picture not found",
            ) from exc

    @application.delete("/pictures/{filename}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_picture(
        filename: str,
        store: Annotated[AvatarStore, Depends(get_store)],
    ) -> Response:
        validate_filename(filename)
        try:
            await store.delete(filename)
        except AvatarNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Picture not found",
            ) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return application


app = create_app()
