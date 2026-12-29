"""Local smoke test. No mission data is written. Demo login generates audit events."""
from concurrent.futures import ThreadPoolExecutor

import httpx

ROLES = {"operator": "task:write", "reviewer": "review:write", "decision": "order:manage"}


def main():
    sessions = {}
    with httpx.Client(base_url="http://127.0.0.1:5173/api/", trust_env=False, timeout=20) as client:
        def check(role):
            headers = {"Authorization": "Bearer " + sessions[role]["access_token"]}
            def get(path):
                return client.get(path, headers=headers).raise_for_status().json()
            me = get("auth/me")
            assert me["role"] == role
            perms = set(get("meta/me/perms")["perms"])
            assert perms.intersection(ROLES.values()) == {ROLES[role]}
            assert get("dashboard/todos")["role"] == role
            print(role, "OK", me["id"])
            return me["id"]

        try:
            for role in ROLES:
                sessions[role] = client.post("auth/demo-login", json={"role": role}).raise_for_status().json()
            with ThreadPoolExecutor(max_workers=3) as pool:
                assert len(set(pool.map(check, ROLES))) == 3
            for role in ROLES:
                token = sessions[role]["refresh_token"]
                sessions[role] = client.post("auth/refresh", json={"refresh_token": token}).raise_for_status().json()
            for role in ROLES:
                check(role)
        finally:
            for data in sessions.values():
                client.post("auth/logout", json={"refresh_token": data["refresh_token"]},
                            headers={"Authorization": "Bearer " + data["access_token"]}).raise_for_status()


if __name__ == "__main__":
    main()
