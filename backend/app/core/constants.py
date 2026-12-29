"""业务常量唯一事实来源：角色/权限、检测类别字典、危害等级、任务状态机。

前端通过 GET /api/meta/* 拉取，ai-service 通过启动参数对齐，禁止在别处硬编码。
"""

# ---------------- 角色 ----------------
ROLES = ("admin", "operator", "reviewer", "decision", "viewer")

ROLE_INFO = {
    "admin": {"name": "系统管理员", "desc": "用户与权限、模型版本、系统参数、审计日志；不参与日常业务流转"},
    "operator": {"name": "巡检操作员", "desc": "创建任务、管理航线设备、采集影像并提交待复核结果"},
    "reviewer": {"name": "复核人员", "desc": "核定或修正最终巡检结果，编制并递交养护处置清单"},
    "decision": {"name": "管养决策人员", "desc": "接收最终复核结果及养护清单，审核派发修复、回填处置、验收并关闭巡检周期"},
    "viewer": {"name": "数据可视化中心", "desc": "动态查看、每日工作量、可视化大屏与校园卫星地图，无任何写操作"},
}

# 权限点 -> 允许角色
PERMS = {
    "user:manage": ["admin"],
    "system:manage": ["admin"],
    "base:write": ["admin", "operator"],        # 路段/设备/航线 写
    "task:write": ["admin", "operator"],        # 任务创建与状态机操作
    "image:write": ["admin", "operator"],       # 影像上传/删除
    "detect:trigger": ["admin", "operator"],    # 触发推理
    "video:write": ["admin", "operator"],      # 视频上传与重试
    "review:submit": ["admin", "operator"],
    "review:write": ["reviewer"],
    "manual:write": ["reviewer"],
    "assessment:write": ["decision"],
    "order:manage": ["decision"],                # 工单创建/审批/关闭
    "order:progress": ["decision"],    # 仅养护执行人员回填
    "report:export": ["decision"],
    "ai:report": ["admin", "reviewer", "decision"],
}

# 角色 -> 权限点集合（由 PERMS 反推，避免两处维护）
ROLE_PERMS: dict[str, set[str]] = {r: set() for r in ROLES}
for _perm, _roles in PERMS.items():
    for _r in _roles:
        ROLE_PERMS[_r].add(_perm)

# ---------------- 检测类别字典（A/B/C 类，D 类为评估维度） ----------------
CATEGORIES = {
    "A01": {"cls": "rock", "name": "落石", "category": "A", "category_name": "道路异物"},
    "A02": {"cls": "fallen_tree", "name": "倒伏树木", "category": "A", "category_name": "道路异物"},
    "A03": {"cls": "deposit", "name": "滑坡堆积", "category": "A", "category_name": "道路异物"},
    "A04": {"cls": "other_obstacle", "name": "其他障碍物", "category": "A", "category_name": "道路异物"},
    "B01": {"cls": "water", "name": "积水", "category": "B", "category_name": "路面状态"},
    "B02": {"cls": "ice_snow", "name": "结冰积雪", "category": "B", "category_name": "路面状态"},
    "B03": {"cls": "surface_damage", "name": "路面损坏", "category": "B", "category_name": "路面状态"},
    "B04": {"cls": "longitudinal_crack", "name": "纵向裂缝", "category": "B", "category_name": "路面状态"},
    "B05": {"cls": "transverse_crack", "name": "横向裂缝", "category": "B", "category_name": "路面状态"},
    "B06": {"cls": "alligator_crack", "name": "网裂", "category": "B", "category_name": "路面状态"},
    "B07": {"cls": "pothole", "name": "坑槽", "category": "B", "category_name": "路面状态"},
    "B08": {"cls": "road_ice", "name": "结冰", "category": "B", "category_name": "路面状态"},
    "B09": {"cls": "road_snow", "name": "积雪", "category": "B", "category_name": "路面状态"},
    "C01": {"cls": "slope_disease", "name": "边坡病害", "category": "C", "category_name": "边坡与隧道"},
    "C02": {"cls": "tunnel_disease", "name": "隧道病害", "category": "C", "category_name": "边坡与隧道"},
    "C03": {"cls": "slope_collapse", "name": "边坡滑塌", "category": "C", "category_name": "边坡与隧道"},
    "C04": {"cls": "unstable_rock", "name": "危岩", "category": "C", "category_name": "边坡与隧道"},
    "C05": {"cls": "protective_net_damage", "name": "防护网破损", "category": "C", "category_name": "边坡与隧道"},
    "C06": {"cls": "retaining_wall_damage", "name": "挡墙破损", "category": "C", "category_name": "边坡与隧道"},
    "C07": {"cls": "tunnel_lining_crack", "name": "隧道衬砌裂缝", "category": "C", "category_name": "边坡与隧道"},
    "C08": {"cls": "tunnel_portal_disease", "name": "隧道口病害", "category": "C", "category_name": "边坡与隧道"},
}

# cls -> 中文名（唯一映射来源，接口与聚合共用）
CLS_NAMES = {item["cls"]: item["name"] for item in CATEGORIES.values()}
CLS_CATEGORIES = {item["cls"]: item["category"] for item in CATEGORIES.values()}

# VLM 长尾零样本类别默认集（可按 ModelVersion.long_tail_classes 扩展）；
# 判定时须校验候选不含 YOLO_TRAINED_CLASSES，避免把已训练类别送 VLM 烧 token。
LONG_TAIL_DEFAULTS = ["A01", "A02", "A03", "B01", "B02", "B03", "C01", "C02"]
YOLO_TRAINED_CLASSES = ["B04", "B05", "B06", "B07"]


def category_name(cls: str | None) -> str:
    return CLS_NAMES.get(cls or "", cls or "")


# cls -> 基线等级（初判用；最终以评估/复核为准）
CLS_BASE_LEVEL = {
    "rock": 4, "fallen_tree": 3, "deposit": 4,
    "water": 3, "ice_snow": 3, "surface_damage": 2,
    "longitudinal_crack": 2, "transverse_crack": 2,
    "alligator_crack": 3, "pothole": 3,
    "slope_disease": 3, "tunnel_disease": 2,
    "other_obstacle": 3, "road_ice": 3, "road_snow": 3, "slope_collapse": 3,
    "unstable_rock": 4, "protective_net_damage": 3, "retaining_wall_damage": 3,
    "tunnel_lining_crack": 2, "tunnel_portal_disease": 3,
}

# ---------------- 危害等级 ----------------
LEVELS = {
    1: {"code": "I", "name": "轻微", "action": "常规养护"},
    2: {"code": "II", "name": "一般", "action": "计划养护"},
    3: {"code": "III", "name": "严重", "action": "限期处置"},
    4: {"code": "IV", "name": "危急", "action": "立即处置，必要时封控"},
}

# ---------------- 任务状态机 ----------------
TASK_STATUS = ("pending", "running", "paused", "completed", "aborted", "cancelled")

TASK_STATUS_NAME = {
    "pending": "待执行", "running": "执行中", "paused": "暂停(断点)",
    "completed": "已完成", "aborted": "异常终止", "cancelled": "已取消",
}

# 允许的状态流转: (当前状态, 动作) -> 新状态
TASK_TRANSITIONS = {
    ("pending", "start"): "running",
    ("running", "pause"): "paused",
    ("paused", "resume"): "running",
    ("running", "complete"): "completed",
    ("running", "abort"): "aborted",
    ("pending", "cancel"): "cancelled",
    ("paused", "cancel"): "cancelled",
}

# ---------------- 影像 ----------------
IMAGE_FORMATS = {"JPEG": {".jpg", ".jpeg"}, "TIFF": {".tif", ".tiff"}, "MP4": {".mp4"}}
