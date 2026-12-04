"""Migration 0027 moves each tenant's departments to their teaching-hospital
division, and back on downgrade, keeping one current division per department."""

import importlib.util
import pathlib
import uuid
from types import ModuleType

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from astemia.catalogue import load_catalogue
from tests.conftest import Api
from tests.e2e.test_service_catalogue import provision

MIGRATION = next(
    (pathlib.Path(__file__).parents[2] / "src/astemia/migrations/versions").glob("*_0027_*.py")
)


def _migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("migration_0027", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree(conn: object, tenant: uuid.UUID) -> dict[str, str]:
    rows = conn.execute(  # type: ignore[attr-defined]
        text(
            "SELECT d.code, p.name FROM org_unit d JOIN org_unit p "
            "ON p.tenant_id = d.tenant_id AND p.id = d.parent_id "
            "WHERE d.tenant_id = :t AND d.unit_type = 'department'"
        ),
        {"t": tenant.bytes},
    )
    return dict(rows.all())


def _open_divisions(conn: object, tenant: uuid.UUID) -> set[str]:
    return set(
        conn.execute(  # type: ignore[attr-defined]
            text(
                "SELECT name FROM org_unit WHERE tenant_id = :t AND unit_type = 'division' "
                "AND effective_to IS NULL"
            ),
            {"t": tenant.bytes},
        ).scalars()
    )


def test_departments_move_between_divisions_both_ways(
    api: Api, factory: sessionmaker[Session]
) -> None:
    m = _migration()
    current = {g["code"]: g["division"] for g in load_catalogue()["groups"]}
    provision(api)
    tid = api.tenant.tenant_id
    with factory() as s:
        conn = s.connection()
        assert _tree(conn, tid) == current  # provisioning uses the current divisions
        assert len(_open_divisions(conn, tid)) == 12
        m._regroup_units(conn, m.PREVIOUS_DIVISION)  # the downgrade
        assert _tree(conn, tid) == m.PREVIOUS_DIVISION
        assert _open_divisions(conn, tid) == set(m.PREVIOUS_DIVISION.values())
        m._regroup_units(conn, current)  # the upgrade again: ended divisions reopen
        assert _tree(conn, tid) == current
        assert _open_divisions(conn, tid) == set(current.values())
        s.rollback()
