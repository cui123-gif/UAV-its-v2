"""后端联通性冒烟测试：认证 -> 基础数据 -> 任务状态机 -> RBAC。

用法：.venv/Scripts/python.exe scripts/smoke_test.py
"""
import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:9000/api"


def call(path, method="GET", body=None, token=None, raw=False):
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    try:
        with urllib.request.urlopen(req, data, timeout=10) as r:
            text = r.read().decode("utf-8")
            return r.status, (text if raw else json.loads(text))
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8")
        try:
            return e.code, json.loads(text)
        except Exception:
            return e.code, text


def main():
    st, res = call("/auth/login", "POST", {"username": "admin", "password": "Admin@uav123"})
    assert st == 200, f"登录失败 {st} {res}"
    admin = res["access_token"]
    print("1. 登录 admin:", st, "OK")

    st, res = call("/roads", "POST", {
        "code": "G320-K10", "name": "G320 K10+000~K25+000",
        "road_class": "国道", "length_km": 15.2,
    }, admin)
    print("2. 新建路段:", st, res if st >= 400 else res.get("code"))

    st, res = call("/tasks", "POST", {"name": "G320灾后巡检", "road_id": 1}, admin)
    print("3. 新建任务:", st, res if st >= 400 else res.get("code"))
    if st >= 400:
        return
    tid = res["id"]

    for action, extra in [
        ("start", {}),
        ("pause", {"checkpoint_waypoint": 37, "progress_percent": 45}),
        ("resume", {}),
        ("complete", {}),
    ]:
        st, res = call(f"/tasks/{tid}/transition", "POST",
                       {"action": action, **extra}, admin)
        print(f"4. 状态机 {action}:", st,
              res if st >= 400 else f"{res['status']} checkpoint={res['checkpoint_waypoint']}")

    st, res = call(f"/tasks/{tid}/transition", "POST", {"action": "start"}, admin)
    print("5. 非法流转(期望422):", st)

    # RBAC：只读用户越权
    call("/users", "POST", {"username": "viewer02", "password": "viewer2026",
                            "role": "viewer"}, admin)
    st, res = call("/auth/login", "POST", {"username": "viewer02", "password": "viewer2026"})
    viewer = res["access_token"]
    st, res = call("/tasks", "POST", {"name": "越权任务"}, viewer)
    print("6. 只读用户建任务(期望403):", st, res.get("detail") if st >= 400 else res)


if __name__ == "__main__":
    main()
