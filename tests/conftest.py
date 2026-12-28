import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pgserver  # noqa: E402

from extract import store  # noqa: E402


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    return pgserver.get_server(tmp_path_factory.mktemp("pgdata"))


@pytest.fixture(scope="session")
def dsn(server):
    return server.get_uri()


@pytest.fixture()
def conn(dsn):
    c = store.connect(dsn)
    store.apply_schema(c)
    with c.transaction():
        c.execute("truncate outbox, reply_drafts, routing_decisions, extractions, emails cascade")
    yield c
    c.close()
