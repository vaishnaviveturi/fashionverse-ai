"""Safe media endpoint for locally cached AI-generated fashion images."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.image_gen_service import GENERATED_DIR, SAFE_FILENAME_RE

router = APIRouter(prefix="/media", tags=["Generated Media"])

MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@router.get("/generated/{filename}")
def get_generated_image(filename: str) -> FileResponse:
    if not SAFE_FILENAME_RE.match(filename):
        raise HTTPException(status_code=400, detail="Invalid media filename.")
    path = (GENERATED_DIR / filename).resolve()
    base = GENERATED_DIR.resolve()
    if base not in path.parents or not path.exists():
        raise HTTPException(status_code=404, detail="Generated image not found.")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "public, max-age=86400"},
    )
