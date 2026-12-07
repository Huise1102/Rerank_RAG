"""用户服务协议与隐私政策：默认文本、发布设置与签署记录。"""

import time

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import SystemSetting, User, UserAgreement, utcnow

SETTING_KEY = "user_agreement"
CLIENTS = ("admin", "user", "mobile")

DEFAULT_VERSION = "1.0"
DEFAULT_TITLE = "用户服务协议与隐私政策（内部测试版）"
DEFAULT_EFFECTIVE_DATE = "2026-12-07"

DEFAULT_CONTENT = """# 用户服务协议与隐私政策（内部测试版）

欢迎使用「校问」校园知识库问答系统（以下简称“本系统”）。本系统是开源产品，供学校内部日常办公与学习使用。登录使用前，请仔细阅读并同意以下约定。

## 一、使用范围

1. 本系统仅用于本校教学、科研、办公等内部场景，当前处于内部测试阶段。
2. 本系统为开源软件，源代码可公开获取，但不代表可以公开传播本校数据、账号和内部资料。
3. 请勿将账号、密码、访问地址、问答内容或系统截图外传、公开发布或用于商业用途。

## 二、账号与安全

1. 账号仅限本人使用，不得转借、共享或出售。
2. 请妥善保管密码，发现账号异常请及时联系管理员。
3. 管理员有权对违规账号采取限制或停用措施。

## 三、信息内容规范

使用本系统提问、反馈或发布内容时，不得制作、复制、发布、传播含有下列内容的信息：

1. 违反国家法律法规、危害国家安全、泄露国家秘密、破坏国家统一的；
2. 涉及政治敏感、民族仇恨、宗教极端、散布谣言、扰乱社会秩序的；
3. 含有血腥、暴力、恐怖、自残、虐待动物等令人不适内容的；
4. 淫秽、色情、赌博、毒品、枪支弹药等违法信息的；
5. 侮辱、诽谤、威胁他人，侵犯他人名誉权、隐私权、知识产权等合法权益的；
6. 广告推广、垃圾信息、恶意刷屏或干扰系统正常运行的；
7. 其他违反法律法规、学校规章制度或公序良俗的内容。

本系统仅用于校内制度、办事流程等知识问答，请勿提问与校园学习办公无关的敏感话题。

## 四、信息与隐私

1. 为保障系统安全与服务质量，系统会记录登录时间、IP 地址、问答记录和操作日志。
2. 上述信息仅用于校内运维、安全审计和服务改进，不对外提供。
3. 请勿在提问中填写身份证号、银行卡号、家庭住址等敏感个人信息。

## 五、内容与责任

1. 系统回答基于校内知识库自动生成，仅供参考，具体以学校正式文件和相关部门答复为准。
2. 因用户违反本协议或法律法规造成的后果，由用户自行承担。
3. 内部测试期间，系统功能可能调整或中断，敬请理解。

## 六、协议更新

本协议如有更新，将在登录页提示；更新后需重新阅读并同意方可继续使用。

如您同意以上内容，请勾选“我已阅读并同意”后登录使用。
"""


def default_agreement() -> dict:
    return {
        "version": DEFAULT_VERSION,
        "title": DEFAULT_TITLE,
        "effective_date": DEFAULT_EFFECTIVE_DATE,
        "content": DEFAULT_CONTENT,
        "updated_at": "",
    }


def normalize_agreement(stored: object) -> dict:
    """把数据库中的协议设置合并到默认值上，忽略空值和非法类型。"""
    agreement = default_agreement()
    if not isinstance(stored, dict):
        return agreement
    for key in ("version", "title", "effective_date", "content"):
        value = stored.get(key)
        if isinstance(value, str) and value.strip():
            agreement[key] = value.strip() if key != "content" else value
    updated_at = stored.get("updated_at")
    if isinstance(updated_at, str):
        agreement["updated_at"] = updated_at
    return agreement


async def get_agreement(db: AsyncSession) -> dict:
    row = await db.get(SystemSetting, SETTING_KEY)
    return normalize_agreement(row.value if row else None)


async def update_agreement(db: AsyncSession, values: dict) -> dict:
    current = await get_agreement(db)
    updated = dict(current)
    for key in ("version", "title", "effective_date", "content"):
        value = values.get(key)
        if value is None:
            continue
        text = str(value).strip() if key != "content" else str(value)
        if not text.strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{key} 不能为空")
        updated[key] = text
    if "content" in values:
        updated["content"] = str(values["content"])
    updated["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    row = await db.get(SystemSetting, SETTING_KEY)
    if row is None:
        db.add(SystemSetting(key=SETTING_KEY, value=updated))
    else:
        row.value = updated
    await db.commit()
    return updated


async def has_agreed(db: AsyncSession, user_id: int, version: str) -> bool:
    result = await db.execute(
        select(UserAgreement.id).where(
            UserAgreement.user_id == user_id,
            UserAgreement.agreement_version == version,
        )
    )
    return result.scalar_one_or_none() is not None


async def record_agreement(
    db: AsyncSession,
    user_id: int,
    version: str,
    client: str,
    ip: str,
    user_agent: str | None,
) -> None:
    """记录用户同意某版本协议；同一用户同一版本只保留一条。"""
    result = await db.execute(
        select(UserAgreement).where(
            UserAgreement.user_id == user_id,
            UserAgreement.agreement_version == version,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        db.add(
            UserAgreement(
                user_id=user_id,
                agreement_version=version,
                client=client if client in CLIENTS else "user",
                ip=ip,
                user_agent=(user_agent or "")[:255],
            )
        )
        return
    row.client = client if client in CLIENTS else row.client
    row.ip = ip
    row.user_agent = (user_agent or "")[:255]
    row.agreed_at = utcnow()


async def list_agreements(
    db: AsyncSession,
    page: int,
    page_size: int,
    version: str | None = None,
) -> dict:
    conditions = []
    if version:
        conditions.append(UserAgreement.agreement_version == version)
    total_stmt = select(func.count()).select_from(UserAgreement)
    stmt = select(UserAgreement, User).join(User, User.id == UserAgreement.user_id)
    if conditions:
        total_stmt = total_stmt.where(*conditions)
        stmt = stmt.where(*conditions)
    total = int((await db.execute(total_stmt)).scalar_one() or 0)
    rows = (
        await db.execute(
            stmt.order_by(UserAgreement.agreed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        {
            "id": agreement.id,
            "user_id": agreement.user_id,
            "username": user.username,
            "display_name": user.display_name,
            "agreement_version": agreement.agreement_version,
            "client": agreement.client,
            "ip": agreement.ip,
            "agreed_at": agreement.agreed_at,
        }
        for agreement, user in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}
