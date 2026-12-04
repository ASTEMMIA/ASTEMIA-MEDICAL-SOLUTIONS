"""Catalogue 2026.12.1: teaching-hospital divisions, new sub-departments, directories C and D.

* The 50 departments are grouped into the twelve clinical divisions of a
  university teaching hospital, and each tenant's departments move under their
  new division (divisions left with no department end).
* 69 sub-department services that the directories name are added.
* Directories C and D (207 and 500 listings) join A and B; directory A gains
  one listing; directory B lists positions 41 and 52 again and no longer lists
  eight others.

Everything is brought to the state of the catalogue files, so the migration
gives the same result on a database migrated step by step and on a new one
(where migration 0004 has already seeded the current catalogue).

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-04
"""

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

from astemia.catalogue import DIRECTORIES, load_catalogue, load_crosswalk

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PREVIOUS_VERSION = "2026.11.3"
PREVIOUS_SNAPSHOT = date(2026, 11, 23)
# Divisions before this migration, for the downgrade.
PREVIOUS_DIVISION = {
    **dict.fromkeys(["D01", "D02", "D03", "D04", "D44"], "Acute unscheduled and critical care"),
    **dict.fromkeys(
        ["D05", "D06", "D07", "D08", "D09", "D10", "D11", "D12", "D40", "D49"],
        "Medicine and integrated community care",
    ),
    **dict.fromkeys(
        ["D13", "D14", "D15", "D16", "D17", "D37", "D38"], "Surgery and procedure services"
    ),
    **dict.fromkeys(
        ["D18", "D19", "D20", "D21", "D43"], "Cancer haematology and supportive services"
    ),
    **dict.fromkeys(["D22", "D23", "D24", "D48"], "Neurosciences and therapy"),
    **dict.fromkeys(
        ["D25", "D26", "D27", "D28", "D29", "D41"], "Women children and family services"
    ),
    **dict.fromkeys(
        ["D30", "D31", "D32", "D33", "D34", "D35", "D36", "D42", "D45", "D46", "D47"],
        "Diagnostics treatments and shared hospital operations",
    ),
    "D39": "Mental health",
    "D50": "Patient family and visitor support",
}
# Directory B listings no longer published on 4 December 2026, for the downgrade.
PREVIOUS_B = [
    (47, "Free Condoms", "https://www.freecondoms.scot/", "D29-02"),
    (
        66,
        "Infertility Clinic",
        "https://www.nhsggc.org.uk/your-health/health-services/assisted-conception-service/",
        "D26-05",
    ),
    (
        83,
        "Microbiology and Virology",
        "https://www.nhsggc.scot/hospitals-services/services-a-to-z/microbiology-and-virology/",
        "D32-04",
    ),
    (142, "Sandyford", "https://www.sandyford.scot/", "D29-01"),
    (147, "Sexual Health Services for under 18s", "https://ypsandyford.scot/", "D29-07"),
    (
        148,
        "Sexual Assault Response Coordination Service (Archway Glasgow)",
        "https://archwayglasgow.scot/",
        "D29-03",
    ),
    (166, "Weight Management", "https://www.nhsggc.org.uk/weightmanagement", "D07-09"),
    (169, "West of Scotland Rape Services", "https://nhswossarc.scot/", "D29-03"),
]
# Services this migration adds, for the downgrade.
ADDED_SERVICES = (
    "D01-07",
    "D01-08",
    "D01-09",
    "D03-11",
    "D03-12",
    "D05-07",
    "D05-08",
    "D05-09",
    "D05-10",
    "D05-11",
    "D06-06",
    "D06-07",
    "D06-08",
    "D06-09",
    "D06-10",
    "D06-11",
    "D06-12",
    "D08-08",
    "D09-05",
    "D12-05",
    "D12-06",
    "D13-06",
    "D13-07",
    "D14-06",
    "D15-08",
    "D16-09",
    "D16-10",
    "D16-11",
    "D16-12",
    "D16-13",
    "D16-14",
    "D16-15",
    "D16-16",
    "D16-17",
    "D16-18",
    "D17-12",
    "D17-13",
    "D17-14",
    "D18-12",
    "D18-13",
    "D18-14",
    "D18-15",
    "D20-10",
    "D21-05",
    "D23-08",
    "D23-09",
    "D25-09",
    "D25-10",
    "D25-11",
    "D26-11",
    "D26-12",
    "D26-13",
    "D27-09",
    "D27-10",
    "D27-11",
    "D27-12",
    "D27-13",
    "D29-08",
    "D30-09",
    "D32-12",
    "D34-10",
    "D34-11",
    "D35-16",
    "D35-17",
    "D35-18",
    "D39-13",
    "D44-05",
    "D47-05",
    "D50-11",
)


def _slug(text: str) -> str:
    """As the application names division units (application/catalogue.py)."""
    return re.sub(r"[^A-Z0-9]+", "-", text.upper()).strip("-")[:28]


def _sync_listings(conn: Any, wanted: dict[tuple[str, int], dict[str, Any]]) -> None:
    have = {
        (r.directory, r.position): r
        for r in conn.execute(
            sa.text(
                "SELECT directory, position, listing, url, service_code, snapshot "
                "FROM service_directory_listing"
            )
        )
    }
    current_names = {w["listing"] for w in wanted.values()}
    for key, row in have.items():
        if key not in wanted:
            conn.execute(
                sa.text(
                    "DELETE FROM service_directory_listing WHERE directory = :d AND position = :p"
                ),
                {"d": key[0], "p": key[1]},
            )
            # Search aliases a tenant made from a listing that is gone, unless
            # another directory still lists the same name.
            if row.listing not in current_names:
                conn.execute(
                    sa.text("DELETE FROM service_alias WHERE alias = :a"), {"a": row.listing}
                )
    for key, w in wanted.items():
        row = have.get(key)
        params = {"d": key[0], "p": key[1], **w}
        if row is None:
            conn.execute(
                sa.text(
                    "INSERT INTO service_directory_listing "
                    "(directory, position, listing, url, service_code, snapshot) "
                    "VALUES (:d, :p, :listing, :url, :service_code, :snapshot)"
                ),
                params,
            )
        elif (row.listing, row.url, row.service_code, row.snapshot) != (
            w["listing"],
            w["url"],
            w["service_code"],
            w["snapshot"],
        ):
            conn.execute(
                sa.text(
                    "UPDATE service_directory_listing SET listing = :listing, url = :url, "
                    "service_code = :service_code, snapshot = :snapshot "
                    "WHERE directory = :d AND position = :p"
                ),
                params,
            )


def _regroup_units(conn: Any, division_of: dict[str, str]) -> None:
    """Move every tenant's departments under the division named for them, making
    the division unit where a tenant has none, and end divisions left empty."""
    now = datetime.now(UTC).replace(tzinfo=None)
    departments = conn.execute(
        sa.text(
            "SELECT d.tenant_id, d.id, d.code, p.code AS parent_code FROM org_unit d "
            "LEFT JOIN org_unit p ON p.tenant_id = d.tenant_id AND p.id = d.parent_id "
            "WHERE d.unit_type = 'department'"
        )
    ).all()
    divisions = {
        (r.tenant_id, r.code): r.id
        for r in conn.execute(
            sa.text("SELECT tenant_id, id, code FROM org_unit WHERE unit_type = 'division'")
        )
    }
    for dep in departments:
        name = division_of.get(dep.code)
        if name is None:
            continue
        code = f"DIV-{_slug(name)}"
        if dep.parent_code == code:
            continue
        unit_id = divisions.get((dep.tenant_id, code))
        if unit_id is None:
            unit_id = uuid.uuid7().bytes
            conn.execute(
                sa.text(
                    "INSERT INTO org_unit (tenant_id, id, version, recorded_at, source_system, "
                    "sensitivity, code, name, unit_type, effective_from) VALUES "
                    "(:t, :id, 1, :now, 'astemia', 'normal', :code, :name, 'division', :now)"
                ),
                {"t": dep.tenant_id, "id": unit_id, "now": now, "code": code, "name": name},
            )
            divisions[(dep.tenant_id, code)] = unit_id
        else:
            # A division made earlier and ended by a later downgrade opens again.
            conn.execute(
                sa.text(
                    "UPDATE org_unit SET effective_to = NULL, version = version + 1 "
                    "WHERE tenant_id = :t AND id = :id AND effective_to IS NOT NULL"
                ),
                {"t": dep.tenant_id, "id": unit_id},
            )
        conn.execute(
            sa.text(
                "UPDATE org_unit SET parent_id = :p, version = version + 1 "
                "WHERE tenant_id = :t AND id = :id"
            ),
            {"p": unit_id, "t": dep.tenant_id, "id": dep.id},
        )
    conn.execute(
        sa.text(
            "UPDATE org_unit d SET d.effective_to = :now, d.version = d.version + 1 "
            "WHERE d.unit_type = 'division' AND d.effective_to IS NULL AND NOT EXISTS "
            "(SELECT 1 FROM (SELECT tenant_id, parent_id FROM org_unit) c "
            "WHERE c.tenant_id = d.tenant_id AND c.parent_id = d.id)"
        ),
        {"now": now},
    )


def upgrade() -> None:
    conn = op.get_bind()
    cat = load_catalogue()
    division_of = {g["code"]: g["division"] for g in cat["groups"]}
    for g in cat["groups"]:
        conn.execute(
            sa.text(
                "UPDATE service_template_group SET division = :d, catalogue_version = :v "
                "WHERE code = :c"
            ),
            {"d": g["division"], "v": cat["version"], "c": g["code"]},
        )
    have = set(conn.execute(sa.text("SELECT code FROM service_template")).scalars())
    for g in cat["groups"]:
        for s in g["services"]:
            if s["code"] not in have:
                conn.execute(
                    sa.table(
                        "service_template",
                        sa.column("code"),
                        sa.column("group_code"),
                        sa.column("name"),
                        sa.column("age_policy"),
                        sa.column("care_settings", sa.JSON),
                    ).insert(),
                    {"group_code": g["code"], **s},
                )
    wanted = {}
    for directory in DIRECTORIES:
        cw = load_crosswalk(directory)
        snapshot = date.fromisoformat(cw["snapshot"])
        for e in cw["entries"]:
            wanted[(directory, e["position"])] = {
                "listing": e["listing"],
                "url": e["url"],
                "service_code": e["service_code"],
                "snapshot": snapshot,
            }
    _sync_listings(conn, wanted)
    _regroup_units(conn, division_of)


def downgrade() -> None:
    conn = op.get_bind()
    wanted = {}
    for r in conn.execute(
        sa.text(
            "SELECT directory, position, listing, url, service_code FROM service_directory_listing "
            "WHERE directory IN ('directory_a', 'directory_b')"
        )
    ):
        if (r.directory, r.position) in {
            ("directory_a", 282),
            ("directory_b", 41),
            ("directory_b", 52),
        }:
            continue  # not listed before this migration (41 and 52: removed by 0010)
        wanted[(r.directory, r.position)] = {
            "listing": r.listing,
            "url": r.url,
            "service_code": r.service_code,
            "snapshot": PREVIOUS_SNAPSHOT,
        }
    for pos, listing, url, code in PREVIOUS_B:
        wanted[("directory_b", pos)] = {
            "listing": listing,
            "url": url,
            "service_code": code,
            "snapshot": PREVIOUS_SNAPSHOT,
        }
    _sync_listings(conn, wanted)
    added = list(ADDED_SERVICES)
    in_use = (
        conn.execute(
            sa.text(
                "SELECT DISTINCT template_code FROM clinical_service WHERE template_code IN :c"
            ).bindparams(sa.bindparam("c", expanding=True)),
            {"c": added},
        )
        .scalars()
        .all()
    )
    if in_use:
        raise RuntimeError(
            "tenants use services this migration added "
            f"({', '.join(sorted(in_use))}); retire them before downgrading"
        )
    conn.execute(
        sa.text("DELETE FROM service_template WHERE code IN :c").bindparams(
            sa.bindparam("c", expanding=True)
        ),
        {"c": added},
    )
    for code, division in PREVIOUS_DIVISION.items():
        conn.execute(
            sa.text(
                "UPDATE service_template_group SET division = :d, catalogue_version = :v "
                "WHERE code = :c"
            ),
            {"d": division, "v": PREVIOUS_VERSION, "c": code},
        )
    _regroup_units(conn, PREVIOUS_DIVISION)
