"""任务状态机：非法流转由调用方映射为 409 冲突。"""
from app.core.constants import TASK_TRANSITIONS


class IllegalTransition(Exception):
    def __init__(self, status: str, action: str):
        self.status = status
        self.action = action
        self.allowed_actions = allowed_actions(status)
        super().__init__(f"任务当前状态 {status} 不允许执行 {action}")


def assert_transition(current: str, action: str) -> str:
    """校验并返回目标状态，非法则抛 IllegalTransition。"""
    nxt = TASK_TRANSITIONS.get((current, action))
    if not nxt:
        raise IllegalTransition(current, action)
    return nxt


def allowed_actions(current: str) -> list[str]:
    return sorted({a for (s, a) in TASK_TRANSITIONS if s == current})
