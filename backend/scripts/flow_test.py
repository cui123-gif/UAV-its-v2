"""业务流程端到端测试：上传 -> 检测(无权重应 503) -> 复核 -> 评估 -> 工单闭环 -> 报告。

说明：为了让"复核/工单"链路在无 ONNX 权重环境下也能被验证，脚本用一条 SQL 直接插入
检测结果（模拟一次真实推理产出）。这是测试脚手架，应用代码本身不产生任何虚拟数据。
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE = "http://127.0.0.1:9000/api"

# 1x1 像素最小 JPEG
TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0a"
    "HBwcJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPDs0NDX/wAALCAABAAEBAREA/8QAFAABAQAAAAAA"
    "AAAAAAAAAAAAAAj/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFAEBAQAAAAAAAAAAAAAAAAAAAAn/"
    "xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAA/AKAA/9k="
)


def call(path, method="GET", body=None, token=None, files=None):
    if files:
        boundary = "----uavboundary"
        data = b""
        for name, (filename, content) in files.items():
            data += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
                     f"filename=\"{filename}\"\r\nContent-Type: image/jpeg\r\n\r\n").encode()
            data += content + b"\r\n"
        data += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(BASE + path, data=data, method="POST")
        req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    else:
        req = urllib.request.Request(BASE + path, method=method)
        req.add_header("Content-Type", "application/json")
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, data, timeout=15) as r:
            text = r.read().decode("utf-8")
            return r.status, (json.loads(text) if text.startswith(("{", "[")) else text)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8")
        try:
            return e.code, json.loads(text)
        except Exception:
            return e.code, text


def login(u, p):
    st, res = call("/auth/login", "POST", {"username": u, "password": p})
    assert st == 200, f"登录失败 {u}: {res}"
    return res["access_token"]


def main():
    admin = login("admin", "Admin@uav123")

    # 建角色账号
    for u, role in [("op01", "operator"), ("rv01", "reviewer"), ("dc01", "decision")]:
        st, res = call("/users", "POST", {"username": u, "password": "Passw0rd2026",
                                          "real_name": u, "role": role}, admin)
        print(f"1. 建账号 {role}:", st, res.get("username") if st == 200 else res.get("detail"))

    op, rv, dc = (login(u, "Passw0rd2026") for u in ("op01", "rv01", "dc01"))

    # 操作员建任务 + 上传影像
    st, task = call("/tasks", "POST", {"name": "流程测试任务"}, op)
    tid = task["id"]
    print("2. 操作员建任务:", st, task.get("code"))
    st, img = call("/images", "POST", None, op,
                   files={"file": ("test.jpg", TINY_JPEG)})
    print("3. 上传影像:", st, (img.get("filename") if st == 200 else img))
    if st == 200:
        call(f"/images", "DELETE" if False else "POST", None, op)  # noop 保持结构清晰

    # 触发检测：无权重/无服务 -> 必须 503，不得伪造结果
    st, res = call(f"/detections/detect/image/{img.get('id', 0)}", "POST", None, op)
    print("4. 触发检测(期望503):", st, res.get("detail") if isinstance(res, dict) else res)

    # 模拟一次真实推理产出（测试脚手架）
    from app.db import SessionLocal
    from app.models import Detection, Image
    db = SessionLocal()
    image = db.query(Image).order_by(Image.id.desc()).first()
    if image:
        db.add(Detection(image_id=image.id, task_id=tid, cls="rock", category="A",
                         conf=0.91, bbox_x=0.2, bbox_y=0.3, bbox_w=0.25, bbox_h=0.2,
                         level=4, review_status="pending"))
        db.commit()
        det_id = db.query(Detection).order_by(Detection.id.desc()).first().id
        print("5. 注入一条检测结果(测试脚手架): id =", det_id)
    else:
        print("5. 无影像，跳过")
        db.close()
        return

    # 复核
    st, res = call("/reviews", "POST", {"detection_id": det_id, "action": "modify",
                                        "level": 3, "comment": "现场核查后下调等级"}, rv)
    print("6. 复核改判:", st, res.get("action") if st == 200 else res)
    st, res = call("/reviews", "POST", {"detection_id": det_id, "action": "confirm"}, rv)
    print("7. 复核确认:", st, res.get("action") if st == 200 else res)

    # 评估
    st, res = call(f"/assessments/generate/{det_id}", "POST", None, op)
    print("8. 生成评估:", st, f"level={res.get('level')} {str(res.get('cause_analysis'))[:40]}..." if st == 200 else res)

    # 工单闭环
    st, order = call("/orders", "POST", {"title": "清理落石", "detection_id": det_id,
                                         "priority": "urgent"}, dc)
    print("9. 决策建工单:", st, order.get("code") if st == 200 else res)
    oid = order["id"]
    for act in ("approved", "dispatched", "processing", "done", "closed"):
        st, res = call(f"/orders/{oid}/action", "POST", {"action": act, "note": act}, dc)
        print(f"10. 工单 {act}:", st, res.get("status") if st == 200 else res.get("detail"))

    st, res = call(f"/orders/{oid}", "GET", None, dc)
    print("11. 工单时间线节点数:", st, len(res.get("events", [])))

    # 报告
    st, res = call("/report/summary", "GET", None, dc)
    print("12. 报告汇总:", st, f"任务数={res.get('task_count')} 检出={res.get('total_detections')}")

    # 越权：操作员尝试审批工单
    st, res = call("/orders", "POST", {"title": "越权工单"}, op)
    print("13. 操作员建工单(期望403):", st, res.get("detail") if st >= 400 else res)
    db.close()


if __name__ == "__main__":
    main()
