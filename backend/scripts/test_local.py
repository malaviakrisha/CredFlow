"""Run CredFlow tests against an isolated, loopback-only PostgreSQL fixture."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit


def main() -> int:
    backend = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="credflow-test-") as tmp:
        root = Path(tmp)
        runtime = root / "run"
        runtime.mkdir(mode=0o700)
        os.environ["XDG_RUNTIME_DIR"] = str(runtime)
        try:
            from pgserver._commands import POSTGRES_BIN_PATH
            import psycopg
        except ImportError:
            print("Install requirements-test.txt in a private virtual environment first.", file=sys.stderr)
            return 2
        def binary(name: str) -> str:
            return str(POSTGRES_BIN_PATH / (name + (".exe" if os.name == "nt" else "")))
        pgdata = str(root / "pgdata")
        pwfile = root / "password"
        password = secrets.token_urlsafe(30)
        pwfile.write_text(password, encoding="ascii")
        pwfile.chmod(0o600)
        with socket.socket(socket.AF_INET) as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        subprocess.run([binary("initdb"), "-D", pgdata, "-U", "postgres", "--no-locale",
                        "--encoding=UTF8", "--auth=scram-sha-256", "--pwfile", str(pwfile)],
                       stdout=subprocess.DEVNULL, check=True)
        pwfile.unlink()
        log = root / "postgres.log"
        options = f"-h 127.0.0.1 -p {port}" + (" -c unix_socket_directories=''" if os.name != "nt" else "")
        started = False
        try:
            subprocess.run([binary("pg_ctl"), "-D", pgdata, "-l", str(log), "-o", options,
                            "-w", "start"], stdout=subprocess.DEVNULL, check=True)
            started = True
            with psycopg.connect(host="127.0.0.1", port=port, user="postgres",
                                 password=password, dbname="postgres", autocommit=True) as connection:
                connection.execute("CREATE DATABASE credflow_test")
            uri = f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/credflow_test"
            assert urlsplit(uri).path == "/credflow_test"
            token = root / "disposable"
            token.write_text(uri, encoding="utf-8")
            token.chmod(0o600)
            env = {
                **os.environ, "APP_ENV": "test", "COOKIE_SECURE": "false",
                "SECRET_KEY": "local-isolated-test-signing-placeholder-only",
                "DATABASE_URL": uri, "DIRECT_DATABASE_URL": uri,
                "CREDFLOW_TEST_MARKER": str(token), "PYTHONDONTWRITEBYTECODE": "1",
                "SUPABASE_URL": "https://placeholder.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "placeholder-only",
                "DOCUMENTS_LOCAL_ROOT": str(root / "documents"),
            }
            python = sys.executable
            subprocess.run([python, "-m", "alembic", "upgrade", "head"], cwd=backend, env=env, check=True)
            args = sys.argv[1:] or ["tests/unit", "tests/integration"]
            return subprocess.run(
                [python, "-m", "pytest", "-p", "no:cacheprovider", "-q",
                 "--ignore=tests/integration/test_security_audit.py", *args],
                cwd=backend, env=env,
            ).returncode
        finally:
            if started:
                subprocess.run([binary("pg_ctl"), "-D", pgdata, "-m", "fast", "-w", "stop"],
                               stdout=subprocess.DEVNULL, check=True)


if __name__ == "__main__":
    raise SystemExit(main())
