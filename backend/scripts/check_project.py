"""Run the same pre-merge checks locally and on a Gitee runner."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]


def run(command: list[str], directory: Path = ROOT, env: dict[str, str] | None = None) -> None:
    print(f"[{directory.name}] {' '.join(command)}", flush=True)
    subprocess.run(command, cwd=directory, env=env, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Merge-base ref for checking whitespace in the proposed changes")
    args = parser.parse_args()
    npm = "npm.cmd" if os.name == "nt" else "npm"
    env = os.environ.copy()
    # Compose is only parsed here. No services or volumes are created.
    for key in ("MYSQL_ROOT_PASSWORD", "MYSQL_PASSWORD", "JWT_SECRET"):
        env.setdefault(key, "local-compose-validation-only-credential")
    try:
        with TemporaryDirectory(prefix="uav-its-checks-") as scratch:
            sqlite_path = (Path(scratch) / "backend.sqlite3").as_posix()
            backend_env = {**os.environ, "APP_ENV": "test", "DATABASE_URL": f"sqlite:///{sqlite_path}",
                           "REDIS_URL": "", "STORAGE_BACKEND": "local"}
            ai_env = {**os.environ, "MODEL_PATH": str(Path(scratch) / "not-installed.onnx"),
                      "DETECTION_PROFILE": "single", "EXTRA_MODELS_MANIFEST": ""}
            run([sys.executable, "-m", "pytest", "-q"], ROOT / "backend", backend_env)
            run([sys.executable, "-m", "pytest", "-q"], ROOT / "ai-service", ai_env)
        run([npm, "test"], ROOT / "frontend")
        run([npm, "run", "build"], ROOT / "frontend")
        run(["docker", "compose", "config", "--quiet"], env=env)
        git = ["git", "-c", "core.fsmonitor=false", "diff", "--check"]
        run([*git, "--cached"])
        run([*git, *([args.base] if args.base else []), "--"])
    except subprocess.CalledProcessError as exc:
        return exc.returncode
    except FileNotFoundError as exc:
        print(f"Missing command: {exc.filename}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
