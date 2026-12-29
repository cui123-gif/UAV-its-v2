"""Prepare an isolated loopback Compose project without copying production secrets."""
from pathlib import Path
import re
import secrets


def prepare(root):
    tmp = root / "tmp"
    tmp.mkdir(exist_ok=True)
    env = tmp / "rehearsal.env"
    if not env.exists():
        with env.open("x", encoding="utf8") as dest:
            for key in ["MYSQL_PASSWORD", "MYSQL_ROOT_PASSWORD", "JWT_SECRET", "BOOTSTRAP_ADMIN_PASSWORD"]:
                dest.write(f"{key}=Ab9{secrets.token_hex(24)}\n")
            dest.write("HTTP_PORT=18080\nHTTPS_PORT=18443\n")
    manifest = (root / "docker-compose.yml").read_text(encoding="utf8")
    manifest = re.sub(r"    container_name: .*\n", "", manifest)
    for var in ("HTTP_PORT", "HTTPS_PORT"):
        match = '"${' + var
        if manifest.count(match) != 1:
            raise ValueError("Unexpected port specification")
        manifest = manifest.replace(match, '"127.0.0.1:${' + var)
    (tmp / "rehearsal.yml").write_text(manifest, encoding="utf8")


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parents[1])
