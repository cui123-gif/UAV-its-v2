"""Guard the complete API surface against accidentally unauthenticated routes."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.constants import PERMS, ROLES, ROLE_PERMS
from app.core.deps import require_perm
from app.main import app


def _dependency_names(dependant):
    for item in dependant.dependencies:
        yield getattr(item.call, "__name__", "")
        yield from _dependency_names(item)


def test_five_role_thirteen_permission_matrix_enforces_every_pair():
    assert len(ROLES) == 5 and len(PERMS) == 15
    for permission, allowed_roles in PERMS.items():
        checker = require_perm(permission)
        for role in ROLES:
            user = SimpleNamespace(role=role)
            if role in allowed_roles:
                assert checker(user) is user
            else:
                with pytest.raises(HTTPException) as exc:
                    checker(user)
                assert exc.value.status_code == 403
            assert (permission in ROLE_PERMS[role]) == (role in allowed_roles)


def test_every_business_api_route_has_authentication_dependency():
    checked = 0
    public = {"login", "demo_login", "refresh", "logout"}
    public_probes = {"/api/health/live", "/api/health/ready"}
    for outer in app.routes:
        if not hasattr(outer, "effective_route_contexts"):
            continue
        for route in outer.effective_route_contexts():
            if not route.path.startswith("/api/") or route.name in public or route.path in public_probes:
                continue
            checked += 1
            assert {"checker", "get_current_user"} & set(_dependency_names(route.dependant)), (
                route.methods, route.path)
    assert checked >= 70
