import socket
from pathlib import Path
from uuid import uuid4

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def pytest_addoption(parser):
    parser.addoption(
        "--postgres",
        action="store_true",
        help="Run against an isolated temporary PostgreSQL cluster (requires pgserver)",
    )


@pytest.fixture(scope="session")
def pg_url(request, tmp_path_factory):
    if not request.config.getoption("--postgres"):
        yield None
        return
    import pgserver

    root = tmp_path_factory.mktemp("postgres")
    data = root / "data"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    pgserver.initdb(
        ["--auth=trust", "--username=postgres", "--no-locale", "--encoding=UTF8"],
        pgdata=data,
    )
    pgserver.pg_ctl(
        [
            "-o",
            f"-h 127.0.0.1 -p {port} -k ''",
            "-l",
            str(root / "postgres.log"),
            "start",
        ],
        pgdata=data,
    )
    try:
        yield f"postgresql://postgres@127.0.0.1:{port}/postgres"
    finally:
        pgserver.pg_ctl(["stop", "-m", "fast"], pgdata=data)


@pytest.fixture
def settings(tmp_path, pg_url):
    if pg_url:
        import psycopg
        from psycopg import sql

        database = "test_" + uuid4().hex
        with psycopg.connect(pg_url, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        url = pg_url.rsplit("/", 1)[0] + "/" + database
    else:
        url = f"sqlite:///{tmp_path / 'test.db'}"
    yield Settings(
        database_url=url,
        pin="731924",
        session_secret="test-only-secret-" * 4,
        origin="http://testserver",
        static_dir=Path("/nonexistent"),
        ai_mode="mock",
    )
    if pg_url:
        with psycopg.connect(pg_url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers={"Origin": "http://testserver"}) as c:
        assert c.post("/api/auth/login", json={"pin": settings.pin}).status_code == 200
        yield c
