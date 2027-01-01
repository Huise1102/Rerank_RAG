from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_current_user, require_admin
from src.db.models import AuditLog, User
from src.db.session import get_db
from src.services.frontend_components import (
    diff_settings,
    flatten_for_client,
    get_frontend_settings,
    registry_payload,
    reset_frontend_settings,
    update_frontend_settings,
)

router = APIRouter(tags=["前端组件"])


class FrontendComponentsUpdate(BaseModel):
    items: dict[str, dict[str, bool]] = Field(default_factory=dict)


@router.get("/frontend-components")
async def read_frontend_components(
    client: str = Query(default="user"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = await get_frontend_settings(db)
    return {
        "client": client,
        "items": flatten_for_client(settings, client),
        "updated_at": settings.get("updated_at", ""),
    }


@router.get("/admin/frontend-components")
async def read_admin_frontend_components(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    settings = await get_frontend_settings(db)
    return {
        "items": registry_payload(settings),
        "updated_at": settings.get("updated_at", ""),
    }


@router.patch("/admin/frontend-components")
async def update_admin_frontend_components(
    payload: FrontendComponentsUpdate,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    before = await get_frontend_settings(db)
    after = await update_frontend_settings(db, payload.items)
    changes = diff_settings(before, after)
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="update_frontend_components",
            target_type="system_setting",
            target_id="frontend_components",
            detail="；".join(changes) if changes else "无变化",
        )
    )
    await db.commit()
    return {
        "items": registry_payload(after),
        "updated_at": after.get("updated_at", ""),
        "changes": changes,
    }


@router.post("/admin/frontend-components/reset")
async def reset_admin_frontend_components(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    before = await get_frontend_settings(db)
    after = await reset_frontend_settings(db)
    changes = diff_settings(before, after)
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="reset_frontend_components",
            target_type="system_setting",
            target_id="frontend_components",
            detail="恢复默认" + (f"；{'；'.join(changes)}" if changes else ""),
        )
    )
    await db.commit()
    return {
        "items": registry_payload(after),
        "updated_at": after.get("updated_at", ""),
        "changes": changes,
    }
