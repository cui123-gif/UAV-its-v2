"""Exercise a dedicated loopback Compose stack via nginx. Writes real rehearsal records."""
import io
import hashlib
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from dotenv import dotenv_values
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
TMP = ROOT / "tmp"
URL = "http://127.0.0.1:18080/api/"
ACCOUNTS = TMP / "rehearsal-accounts.json"
ROLES = {"operator": "演示巡检员", "reviewer": "演示复核员", "decision": "演示决策员"}


def request(client, method, path, expected=(200,), **kwargs):
    response = client.request(method, path, **kwargs)
    if response.status_code not in expected:
        detail = "" if path.startswith(("auth", "users")) else response.text[:250]
        raise RuntimeError(f"{method} {path} -> {response.status_code} {detail}")
    return response.json()


def login(client, username, password):
    pair = request(client, "POST", "auth/login", json=dict(username=username, password=password))
    client.headers["Authorization"] = "Bearer " + pair["access_token"]
    return pair["refresh_token"]


def prepare(client):
    if not ACCOUNTS.exists():
        credentials = {role: {"username": role + "01" if role != "admin" else "admin",
                              "password": "Demo9" + secrets.token_hex(12)} for role in ["admin", *ROLES]}
        ACCOUNTS.write_text(json.dumps(credentials, indent=2))
    credentials = json.loads(ACCOUNTS.read_text())
    init = TMP / "rehearsal-initialized"
    if not init.exists():
        initial = dotenv_values(TMP / "rehearsal.env")["BOOTSTRAP_ADMIN_PASSWORD"]
        login(client, "admin", initial)
        request(client, "PUT", "auth/password", json=dict(old_password=initial,
                                                        new_password=credentials["admin"]["password"]))
        init.touch()
    token = login(client, **credentials["admin"])
    existing = request(client, "GET", "users")
    for role, real_name in ROLES.items():
        if not any(user["username"] == credentials[role]["username"] for user in existing):
            request(client, "POST", "users", json=dict(**credentials[role], role=role, real_name=real_name))
    request(client, "POST", "auth/logout", json={"refresh_token": token})
    return credentials


def run(clients, ids, sample):
    op, rev, dec = clients.values()
    def post(c, path, **payload):
        return request(c, "POST", path, json=payload)
    def todo(c, kind):
        items = request(c, "GET", "dashboard/todos")["items"]
        assert any(row["type"] == kind for row in items), (kind, items)
    tag = time.strftime("%m%d%H%M%S") + secrets.token_hex(2)
    road = post(op, "roads", name="联调演示路段"+tag, code="R"+tag, length_km=1)
    task = post(op, "tasks", name="三岗实测-"+tag, road_id=road["id"], total_waypoints=3)
    tid = task["id"]
    print("task", tid, task["code"], flush=True)
    for action in ("start", "pause", "resume"):
        if action == "pause":
            request(op, "POST", f"tasks/{tid}/transition", (400,), json={"action": action})
        post(op, f"tasks/{tid}/transition", action=action, reason="演示断点续飞",
             checkpoint_waypoint=1 if action == "pause" else None)
    job = request(op, "POST", "video-inspections", (202,), data={"task_id": tid},
                  files={"file": (sample.name, sample.read_bytes(), "image/jpeg")})
    for _ in range(120):
        job = request(op, "GET", f"video-inspections/{job['id']}")
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(1)
    print("vision", job["id"], job["status"], job.get("detection_count"), job.get("error_message"), flush=True)
    assert job["status"] == "completed" and job["detection_count"]
    assert post(op, f"tasks/{tid}/transition", action="complete")["status"] == "completed"
    todo(rev, "review_pending")
    queue = request(rev, "GET", f"reviews/queue?task_id={tid}")
    primary = next(d for d in queue if d["cls"] == sample.stem and not d["suspect"])
    did = primary["id"]
    # Verify actual stored boxes against local labels before automated review.
    truth = json.loads((sample.parent / "labels.json").read_text())[sample.stem]["boxes"]
    for row in sorted(queue, key=lambda r: -r["conf"]):
        assert row["cls"] == sample.stem
        x, y, w, h = row["bbox"]
        def overlap(box):
            a, b, width, height = box
            area = max(0, min(a+width, x+w)-max(a,x)) * max(0, min(b+height, y+h)-max(b,y))
            return area / (width*height + w*h - area) if area else 0
        best = max(truth, key=overlap)
        assert overlap(best) >= .5, "Rehearsal detection requires manual review"
        truth.remove(best)
    config = ROOT/"weights/inspection_7cls.enhanced.json"
    ensemble = json.loads(config.read_bytes())
    rule = ensemble["classes"][sample.stem]
    views = rule["views"]
    if primary.get("source_model_id") == "ensemble" and "day_views" in rule:
        views = rule["day_views"]
    expected = (ensemble["views"][views[0]]["sha256"] if len(views) == 1
                else hashlib.sha256(config.read_bytes()).hexdigest())
    assert primary["source_model_sha256"] == expected, "Wrong deployed model"
    review = dict(detection_id=did, action="confirm", comment="演示样本与标注核对")
    request(op, "POST", "reviews", (403,), json=review)
    for row in queue:
        post(rev, "reviews", detection_id=row["id"], action="confirm", comment=review["comment"])
    assert not request(rev, "GET", f"reviews/queue?task_id={tid}")
    request(rev, "POST", "reviews", (409,), json=review)
    todo(dec, "hazard_high" if primary["level"] >= 3 else "hazard_reviewed")
    assessment = post(dec, f"assessments/generate/{did}")
    order = post(dec, "orders", title="演示养护处置-"+tag, assessment_id=assessment["id"],
                 detection_id=did, assignee_unit="演示养护组")
    path = f"orders/{order['id']}"
    print("review / assessment / order", did, assessment["id"], order["code"], flush=True)
    request(rev, "POST", path+"/action", (403,), json={"action":"approved"})
    for client, action, kind in [(dec,"approved","order_pending"),(dec,"dispatched","order_approved"),
                                  (dec,"processing","order_dispatched"),(dec,"done","order_processing"),
                                  (dec,"closed","order_done")]:
        todo(client, kind)
        if action == "dispatched":
            request(op, "POST", path+"/action", (403,), json={"action": action})
        assert post(client, path+"/action", action=action, note="演示操作 "+action)["status"] == action
    events = request(dec, "GET", path)["events"]
    assert [e["event"] for e in events] == ["created","approved","dispatched","processing","done","closed"]
    assert [e["actor_id"] for e in events] == [ids["decision"]] * 6
    assert request(dec, "GET", f"tasks/{tid}")["stats"]["closed_loop"] is True
    summary = request(dec, "GET", f"report/summary?task_id={tid}")["rows"][0]
    assert summary["closed_count"] == summary["order_count"] == 1
    request(op, "GET", f"report/export?task_id={tid}", (403,))
    report = dec.get(f"report/export?task_id={tid}").raise_for_status().content
    row = list(load_workbook(io.BytesIO(report), read_only=True).active.values)[1]
    assert row[0] == task["code"] and row[-2:] == (1, 1)
    out = ROOT/"output/rehearsal"
    out.mkdir(exist_ok=True, parents=True)
    (out/f"{tid}.xlsx").write_bytes(report)
    evidence = dict(task=tid, job=job["id"], detection=did, cls=primary["cls"], confidence=primary["conf"],
                    sha256=primary["source_model_sha256"], assessment=assessment["id"],
                    order=order["code"], events=events, report=row, pending=0, reviewed=len(queue))
    (out/f"{tid}.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf8")
    print("PASS", tid, row, flush=True)


def prepare_samples():
    folder = ROOT / "output/rehearsal/samples"
    folder.mkdir(parents=True, exist_ok=True)
    labels = Path(__file__).with_name("rehearsal_samples.json").read_bytes()
    for name, spec in json.loads(labels).items():
        target = folder / (name + ".jpg")
        if not target.exists():
            source = ROOT / "training_data/road_inspection_multi_ice/images/test" / spec["source"]
            target.write_bytes(source.read_bytes())
    (folder / "labels.json").write_bytes(labels)
    return folder


def main():
    folder = prepare_samples()
    def session():
        return httpx.Client(base_url=URL, trust_env=False, timeout=40)
    with session() as admin:
        assert request(admin, "GET", "health")["env"] == "prod"
        credentials = prepare(admin)
    clients = {r: session() for r in ROLES}
    tokens = {}
    def identify(role):
        c = clients[role]
        tokens[role] = login(c, **credentials[role])
        me = request(c, "GET", "auth/me")
        assert me["role"] == role
        return me["id"]
    try:
        with ThreadPoolExecutor(3) as pool:
            ids = dict(zip(ROLES, pool.map(identify, ROLES)))
        assert len(set(ids.values())) == 3
        print("concurrent identities", ids, flush=True)
        for name in ("alligator_crack", "water", "road_ice", "pothole"):
            run(clients, ids, folder / f"{name}.jpg")
    finally:
        for role, c in clients.items():
            if role in tokens:
                c.post("auth/logout", json={"refresh_token": tokens[role]})
            c.close()


if __name__ == "__main__":
    main()
