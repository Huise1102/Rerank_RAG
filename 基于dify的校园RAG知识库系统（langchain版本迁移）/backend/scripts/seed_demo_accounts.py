"""批量创建演示账号：部门管理员 10、学生 30、教职工 30、干部 30。

按实际组织归属分配：学生只归学工处；教职工与干部分布到各部门；部门管理员每部门 2 个。
账号统一初始密码 sqxy123456，首次登录强制改密；已存在的账号不会被覆盖，仅校正所属部门。
"""

import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402

from scripts.init_db import seed_departments  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.db.models import Department, User  # noqa: E402
from src.db.session import async_session_factory, engine  # noqa: E402

INITIAL_PASSWORD = "sqxy123456"
DEPARTMENT_ORDER = ["教务处", "学工处", "党委部", "综合类", "其他"]

# 角色 -> 各部门分配人数；学生只属于学工处
ROLE_PLANS = [
    (
        "dept_admin",
        "deptadmin",
        "部门管理员",
        {"教务处": 2, "学工处": 2, "党委部": 2, "综合类": 2, "其他": 2},
    ),
    ("student", "student", "学生", {"学工处": 30}),
    (
        "staff",
        "teacher",
        "教职工",
        {"教务处": 6, "学工处": 6, "党委部": 6, "综合类": 6, "其他": 6},
    ),
    (
        "cadre",
        "cadre",
        "干部",
        {"教务处": 6, "学工处": 6, "党委部": 6, "综合类": 6, "其他": 6},
    ),
]


async def seed_accounts() -> None:
    async with async_session_factory() as db:
        await seed_departments(db)

        result = await db.execute(
            select(Department).order_by(Department.sort_order, Department.id)
        )
        departments = result.scalars().all()
        if len(departments) != 5:
            raise RuntimeError(f"部门数量应为 5 个，当前为 {len(departments)} 个")
        department_by_name = {item.name: item for item in departments}

        existing = {
            item.username: item
            for item in (await db.execute(select(User))).scalars().all()
        }
        password_hash = hash_password(INITIAL_PASSWORD)

        created = 0
        updated = 0
        unchanged = 0
        summary: dict[str, int] = {}

        for role, prefix, label, allocation in ROLE_PLANS:
            seq = 0
            total = 0
            for department_name in DEPARTMENT_ORDER:
                department = department_by_name[department_name]
                for _ in range(allocation.get(department_name, 0)):
                    seq += 1
                    total += 1
                    username = f"{prefix}{seq:02d}"
                    user = existing.get(username)
                    if user is not None:
                        # 只校正演示账号的部门，不改密码、角色与状态
                        if (
                            user.department_id != department.id
                            or user.department != department.name
                        ):
                            user.department_id = department.id
                            user.department = department.name
                            updated += 1
                        else:
                            unchanged += 1
                        continue
                    db.add(
                        User(
                            username=username,
                            password_hash=password_hash,
                            display_name=f"{label}{seq:02d}",
                            role=role,
                            department_id=department.id,
                            department=department.name,
                            status="active",
                            must_change_password=True,
                        )
                    )
                    created += 1
            summary[label] = total

        await db.commit()

        print(
            "部门管理员：{dept_admin}，学生：{student}，教职工：{staff}，干部：{cadre}".format(
                dept_admin=summary["部门管理员"],
                student=summary["学生"],
                staff=summary["教职工"],
                cadre=summary["干部"],
            )
        )
        print(f"新建账号 {created} 个，调整部门 {updated} 个，保持不变 {unchanged} 个")
        print(f"统一初始密码：{INITIAL_PASSWORD}，首次登录强制修改")


if __name__ == "__main__":
    async def main() -> None:
        await seed_accounts()
        await engine.dispose()

    asyncio.run(main())
