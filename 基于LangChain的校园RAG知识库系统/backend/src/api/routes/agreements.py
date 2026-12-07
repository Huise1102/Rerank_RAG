from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_current_user, require_admin
from src.db.models import AuditLog, User
from src.db.session import get_db
from src.services.agreement_service import (
    get_agreement,
    has_agreed,
    list_agreements,
    update_agreement,
)

router = APIRouter(tags=["用户协议"])


class AgreementUpdateRequest(BaseModel):
    version: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=200)
    effective_date: str | None = Field(default=None, max_length=20)
    content: str | None = None


@router.get("/agreements/current")
async def read_current_agreement(db: AsyncSession = Depends(get_db)):
    """登录前读取当前协议全文。"""
    return await get_agreement(db)


@router.get("/agreements/status")
async def read_agreement_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    agreement = await get_agreement(db)
    return {
        "version": agreement["version"],
        "title": agreement["title"],
        "agreed": await has_agreed(db, user.id, agreement["version"]),
    }


@router.get("/admin/agreement")
async def read_admin_agreement(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    return await get_agreement(db)


@router.put("/admin/agreement")
async def update_admin_agreement(
    payload: AgreementUpdateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    before = await get_agreement(db)
    after = await update_agreement(db, payload.model_dump(exclude_none=True))
    changes: list[str] = []
    if before.get("version") != after.get("version"):
        changes.append(f"版本 {before.get('version')}→{after.get('version')}")
    if before.get("title") != after.get("title"):
        changes.append("标题已更新")
    if before.get("effective_date") != after.get("effective_date"):
        changes.append(f"生效日期 {before.get('effective_date')}→{after.get('effective_date')}")
    if before.get("content") != after.get("content"):
        changes.append("正文已更新")
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="update_user_agreement",
            target_type="system_setting",
            target_id="user_agreement",
            detail="；".join(changes) if changes else "无变化",
        )
    )
    await db.commit()
    return after


@router.get("/admin/agreements/records")
async def read_agreement_records(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    version: str | None = Query(default=None),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    return await list_agreements(db, page, page_size, version)
