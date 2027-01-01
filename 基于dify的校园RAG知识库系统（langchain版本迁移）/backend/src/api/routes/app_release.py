import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.core.config import settings

router = APIRouter(tags=["应用更新"])

RELEASE_DIR_NAME = "app_release"
DEFAULT_DOWNLOAD_PATH = "/api/v1/app/download"


def release_dir() -> Path:
    return settings.data_path / RELEASE_DIR_NAME


def read_manifest() -> dict:
    manifest = release_dir() / "version.json"
    if not manifest.is_file():
        raise HTTPException(status_code=404, detail="未配置应用版本信息")
    try:
        return json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="应用版本信息格式错误") from exc


def latest_apk(manifest: dict) -> Optional[Path]:
    name = str(manifest.get("apkFile") or "").strip()
    if name:
        path = release_dir() / name
        return path if path.is_file() else None
    files = sorted(
        release_dir().glob("*.apk"), key=lambda item: item.stat().st_mtime, reverse=True
    )
    return files[0] if files else None


@router.get("/app/version")
async def app_version():
    """返回最新应用版本清单，供移动端检查更新。"""
    manifest = read_manifest()
    apk = latest_apk(manifest)
    if not apk:
        raise HTTPException(status_code=404, detail="未上传应用安装包")
    payload = dict(manifest)
    payload.setdefault("downloadUrl", DEFAULT_DOWNLOAD_PATH)
    return payload


@router.get("/app/download")
async def app_download():
    """下载最新应用安装包。"""
    apk = latest_apk(read_manifest())
    if not apk:
        raise HTTPException(status_code=404, detail="未上传应用安装包")
    return FileResponse(
        apk,
        media_type="application/vnd.android.package-archive",
        filename=apk.name,
    )
