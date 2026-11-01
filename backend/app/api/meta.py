"""字典下发：类别、等级、角色、任务状态，前端启动时拉取，禁止前端硬编码。"""
from fastapi import APIRouter, Depends

from app.core.constants import (
    CATEGORIES, CLS_BASE_LEVEL, LEVELS, ROLE_INFO, ROLE_PERMS, ROLES,
    TASK_STATUS, TASK_STATUS_NAME, TASK_TRANSITIONS,
)
from app.core.deps import get_current_user

router = APIRouter(prefix="/meta", tags=["字典"])


@router.get("/categories")
def categories(_u=Depends(get_current_user)):
    return [
        {"key": k, **v, "base_level": CLS_BASE_LEVEL.get(v["cls"], 2)}
        for k, v in CATEGORIES.items()
    ]


@router.get("/levels")
def levels(_u=Depends(get_current_user)):
    return [{"level": k, **v} for k, v in LEVELS.items()]


@router.get("/roles")
def roles(_u=Depends(get_current_user)):
    return [{"code": r, **ROLE_INFO[r], "perms": sorted(ROLE_PERMS[r])} for r in ROLES]


@router.get("/task-status")
def task_status(_u=Depends(get_current_user)):
    return {
        "status": [{"code": s, "name": TASK_STATUS_NAME[s]} for s in TASK_STATUS],
        "transitions": [{"from": f, "action": a, "to": t}
                        for (f, a), t in TASK_TRANSITIONS.items()],
    }


@router.get("/me/perms")
def my_perms(user=Depends(get_current_user)):
    return {"role": user.role, "role_name": ROLE_INFO[user.role]["name"],
            "perms": sorted(ROLE_PERMS.get(user.role, set()))}
