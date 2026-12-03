"""Alembic migrations: a new database, a legacy v2 database that gets adopted, the refused ones.

Database tests run on MySQL and on SQLite through ``empty_engine``. On MySQL they work on the
test database only (emptied before each test, rebuilt when this module ends).

The legacy database is built from tests/fixtures/legacy_v2/: a frozen copy of the schema and
seed files as they were before the migrations existed.

EXPECTED_* describe the schema at the latest revision: a new revision that changes the
schema must update them.
"""

import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError

import migrate
from app.config import Settings, get_settings
from app.db import create_db_engine
from app.db_init import run_sqlite_scripts
from app.db_migrations import (
    BASELINE_REVISION,
    LEGACY_V2_COLUMNS,
    MIGRATIONS_DIR,
    UnsupportedDatabaseError,
    upgrade_database,
)
from tests.mysql_setup import run_mysql_test_scripts

BACKEND_DIR = Path(__file__).resolve().parents[1]
LEGACY_DIR = Path(__file__).resolve().parent / "fixtures" / "legacy_v2"
VERSION_TABLE = "alembic_version"

# PyMySQL reports a CHECK violation (MySQL error 3819) as OperationalError, while FK and
# UNIQUE violations and every SQLite constraint are IntegrityError: both mean "rejected".
CONSTRAINT_ERRORS = (IntegrityError, OperationalError)

# (name, nullable), in the order the columns have in the table.
EXPECTED_COLUMNS = {
    "users": [
        ("id", False),
        ("username", False),
        ("password_hash", False),
        ("role", False),
        ("created_at", False),
        ("is_active", False),
    ],
    "product_families": [("id", False), ("family_name", False), ("description", True)],
    "cycle_phases": [("id", False), ("family_id", False), ("phase_number", False), ("phase_name", False)],
    "diagnostics": [
        ("id", False),
        ("symptom_description", False),
        ("affected_component", False),
        ("probable_cause", False),
        ("recommended_solution", False),
        ("family_id", True),
        ("cycle_phase_id", True),
        ("created_by", False),
        ("created_at", False),
        ("updated_at", False),
        ("component_id", True),
        ("updated_by", True),
        ("validation_status", False),
    ],
    "diagnostics_history": [
        ("id", False),
        ("diagnostic_id", False),
        ("operation", False),
        ("changed_by", True),
        ("changed_at", False),
        ("symptom_description", False),
        ("affected_component", False),
        ("probable_cause", False),
        ("recommended_solution", False),
        ("family_id", True),
        ("cycle_phase_id", True),
        ("component_id", True),
        ("validation_status", False),
    ],
    "assets": [
        ("id", False),
        ("parent_id", True),
        ("asset_type", False),
        ("code", False),
        ("name", False),
        ("is_active", False),
        ("created_at", False),
        ("updated_at", False),
    ],
    "legacy_components": [
        ("id", False),
        ("asset_id", True),
        ("code", False),
        ("name", False),
        ("is_active", False),
        ("created_at", False),
        ("updated_at", False),
    ],
    "diagnosis_sessions": [
        ("id", False),
        ("conversation_id", False),
        ("user_id", True),
        ("family_id", True),
        ("cycle_phase_id", True),
        ("station_asset_id", True),
        ("machine_asset_id", True),
        ("started_at", False),
        ("last_status", False),
        ("last_confidence", True),
        ("outcome", False),
        ("resolved_diagnostic_id", True),
        ("outcome_note", True),
        ("outcome_updated_at", True),
        ("closed_at", True),
    ],
    "diagnosis_turns": [
        ("id", False),
        ("session_id", False),
        ("turn_index", False),
        ("operator_text", False),
        ("status", False),
        ("confidence", True),
        ("mode", False),
        ("ai_fallback", False),
        ("hypotheses_json", False),
        ("unknown_probability", True),
        ("created_at", False),
    ],
    "usage_counters": [
        ("id", False),
        ("stat_date", False),
        ("family_id", False),
        ("cycle_phase_id", False),
        ("line_asset_id", False),
        ("station_asset_id", False),
        ("outcome", False),
        ("last_status", False),
        ("last_confidence", False),
        ("resolved_diagnostic_id", False),
        ("session_count", False),
    ],
    # --- 0007: registry and problems ---
    "plant": [("id", False), ("code", False), ("name", False), ("created_at", False), ("updated_at", False)],
    "production_lines": [
        ("id", False),
        ("code", False),
        ("name", False),
        ("is_active", False),
        ("created_at", False),
        ("updated_at", False),
    ],
    "stations": [
        ("id", False),
        ("line_id", False),
        ("code", False),
        ("name", False),
        ("position", False),
        ("is_active", False),
        ("created_at", False),
        ("updated_at", False),
    ],
    "components": [
        ("id", False),
        ("line_id", False),
        ("station_id", False),
        ("code", False),
        ("name", False),
        ("component_type", True),
        ("manufacturer_model", True),
        ("is_active", False),
        ("created_at", False),
        ("updated_at", False),
    ],
    "product_models": [("id", False), ("name", False), ("is_active", False), ("created_at", False), ("updated_at", False)],
    "model_variants": [
        ("id", False),
        ("model_id", False),
        ("code", False),
        ("is_active", False),
        ("created_at", False),
        ("updated_at", False),
    ],
    "line_variants": [("id", False), ("line_id", False), ("variant_id", False)],
    "problems": [
        ("id", False),
        ("description", False),
        ("validation_status", False),
        ("created_by", False),
        ("updated_by", True),
        ("created_at", False),
        ("updated_at", False),
    ],
    "problem_causes": [("id", False), ("problem_id", False), ("position", False), ("description", False)],
    "cause_solutions": [("id", False), ("cause_id", False), ("position", False), ("description", False)],
    "problem_lines": [("id", False), ("problem_id", False), ("line_id", False)],
    "problem_components": [("id", False), ("problem_id", False), ("line_id", False), ("component_id", False)],
    "problem_models": [("id", False), ("problem_id", False), ("model_id", False)],
    "problem_variants": [("id", False), ("problem_id", False), ("variant_id", False)],
    "problems_history": [
        ("id", False),
        ("problem_id", False),
        ("operation", False),
        ("changed_by", True),
        ("changed_at", False),
        ("validation_status", False),
        ("snapshot_json", False),
    ],
    # --- 0008: consultation log of the 3.0 chat ---
    "chat_sessions": [
        ("id", False),
        ("conversation_id", False),
        ("user_id", True),
        ("line_id", False),
        ("component_id", True),
        ("model_id", True),
        ("variant_id", True),
        ("started_at", False),
        ("last_status", False),
        ("last_confidence", True),
        ("outcome", False),
        ("resolved_problem_id", True),
        ("resolved_cause_position", True),
        ("resolved_solution_position", True),
        ("outcome_note", True),
        ("outcome_updated_at", True),
        ("closed_at", True),
    ],
    "chat_turns": [
        ("id", False),
        ("session_id", False),
        ("turn_index", False),
        ("operator_text", False),
        ("status", False),
        ("confidence", True),
        ("mode", False),
        ("ai_fallback", False),
        ("hypotheses_json", False),
        ("unknown_probability", True),
        ("created_at", False),
    ],
    "chat_usage_counters": [
        ("id", False),
        ("stat_date", False),
        ("line_id", False),
        ("component_id", False),
        ("model_id", False),
        ("variant_id", False),
        ("outcome", False),
        ("last_status", False),
        ("last_confidence", False),
        ("resolved_problem_id", False),
        ("resolved_cause_position", False),
        ("resolved_solution_position", False),
        ("session_count", False),
    ],
}
# The four tables of a v2 database, before the migrations existed.
LEGACY_TABLES = ("cycle_phases", "diagnostics", "product_families", "users")
# Tables created by revisions after the baseline, children before parents.
NEW_TABLES_CHILD_FIRST = (
    "chat_usage_counters",
    "chat_turns",
    "chat_sessions",
    "problems_history",
    "problem_variants",
    "problem_models",
    "problem_components",
    "problem_lines",
    "cause_solutions",
    "problem_causes",
    "problems",
    "line_variants",
    "model_variants",
    "product_models",
    "components",
    "stations",
    "production_lines",
    "plant",
    "diagnostics_history",
    "usage_counters",
    "diagnosis_turns",
    "diagnosis_sessions",
    "legacy_components",
    "assets",
)
# name -> (table, columns, referred table, referred columns, ON DELETE, ON UPDATE)
EXPECTED_FOREIGN_KEYS = {
    "fk_cycle_phases_family": ("cycle_phases", ["family_id"], "product_families", ["id"], "RESTRICT", "CASCADE"),
    "fk_diagnostics_family": ("diagnostics", ["family_id"], "product_families", ["id"], "RESTRICT", "RESTRICT"),
    "fk_diagnostics_phase_family": (
        "diagnostics",
        ["cycle_phase_id", "family_id"],
        "cycle_phases",
        ["id", "family_id"],
        "RESTRICT",
        "RESTRICT",
    ),
    "fk_diagnostics_created_by": ("diagnostics", ["created_by"], "users", ["id"], "RESTRICT", "CASCADE"),
    "fk_diagnostics_component": ("diagnostics", ["component_id"], "legacy_components", ["id"], "RESTRICT", "RESTRICT"),
    "fk_assets_parent": ("assets", ["parent_id"], "assets", ["id"], "RESTRICT", "RESTRICT"),
    "fk_components_asset": ("legacy_components", ["asset_id"], "assets", ["id"], "RESTRICT", "RESTRICT"),
    "fk_diagnosis_sessions_user": ("diagnosis_sessions", ["user_id"], "users", ["id"], "SET NULL", "CASCADE"),
    "fk_diagnosis_sessions_family": ("diagnosis_sessions", ["family_id"], "product_families", ["id"], "RESTRICT", "RESTRICT"),
    "fk_diagnosis_sessions_phase": ("diagnosis_sessions", ["cycle_phase_id"], "cycle_phases", ["id"], "RESTRICT", "RESTRICT"),
    "fk_diagnosis_sessions_station": ("diagnosis_sessions", ["station_asset_id"], "assets", ["id"], "RESTRICT", "RESTRICT"),
    "fk_diagnosis_sessions_machine": ("diagnosis_sessions", ["machine_asset_id"], "assets", ["id"], "RESTRICT", "RESTRICT"),
    "fk_diagnosis_sessions_resolved": (
        "diagnosis_sessions",
        ["resolved_diagnostic_id"],
        "diagnostics",
        ["id"],
        "SET NULL",
        "CASCADE",
    ),
    "fk_diagnostics_updated_by": ("diagnostics", ["updated_by"], "users", ["id"], "RESTRICT", "CASCADE"),
    "fk_diagnostics_history_user": ("diagnostics_history", ["changed_by"], "users", ["id"], "SET NULL", "CASCADE"),
    "fk_diagnosis_turns_session": ("diagnosis_turns", ["session_id"], "diagnosis_sessions", ["id"], "CASCADE", "CASCADE"),
    # --- 0007 ---
    "fk_stations_line": ("stations", ["line_id"], "production_lines", ["id"], "RESTRICT", "RESTRICT"),
    "fk_components_station": ("components", ["station_id", "line_id"], "stations", ["id", "line_id"], "RESTRICT", "RESTRICT"),
    "fk_model_variants_model": ("model_variants", ["model_id"], "product_models", ["id"], "RESTRICT", "RESTRICT"),
    "fk_line_variants_line": ("line_variants", ["line_id"], "production_lines", ["id"], "RESTRICT", "RESTRICT"),
    "fk_line_variants_variant": ("line_variants", ["variant_id"], "model_variants", ["id"], "RESTRICT", "RESTRICT"),
    "fk_problems_created_by": ("problems", ["created_by"], "users", ["id"], "RESTRICT", "CASCADE"),
    "fk_problems_updated_by": ("problems", ["updated_by"], "users", ["id"], "RESTRICT", "CASCADE"),
    "fk_problem_causes_problem": ("problem_causes", ["problem_id"], "problems", ["id"], "CASCADE", "CASCADE"),
    "fk_cause_solutions_cause": ("cause_solutions", ["cause_id"], "problem_causes", ["id"], "CASCADE", "CASCADE"),
    "fk_problem_lines_problem": ("problem_lines", ["problem_id"], "problems", ["id"], "CASCADE", "CASCADE"),
    "fk_problem_lines_line": ("problem_lines", ["line_id"], "production_lines", ["id"], "RESTRICT", "RESTRICT"),
    "fk_problem_components_problem_line": (
        "problem_components",
        ["problem_id", "line_id"],
        "problem_lines",
        ["problem_id", "line_id"],
        "CASCADE",
        "CASCADE",
    ),
    "fk_problem_components_component": (
        "problem_components",
        ["component_id", "line_id"],
        "components",
        ["id", "line_id"],
        "RESTRICT",
        "RESTRICT",
    ),
    "fk_problem_models_problem": ("problem_models", ["problem_id"], "problems", ["id"], "CASCADE", "CASCADE"),
    "fk_problem_models_model": ("problem_models", ["model_id"], "product_models", ["id"], "RESTRICT", "RESTRICT"),
    "fk_problem_variants_problem": ("problem_variants", ["problem_id"], "problems", ["id"], "CASCADE", "CASCADE"),
    "fk_problem_variants_variant": ("problem_variants", ["variant_id"], "model_variants", ["id"], "RESTRICT", "RESTRICT"),
    "fk_problems_history_user": ("problems_history", ["changed_by"], "users", ["id"], "SET NULL", "CASCADE"),
    # --- 0008 ---
    "fk_chat_sessions_user": ("chat_sessions", ["user_id"], "users", ["id"], "SET NULL", "CASCADE"),
    "fk_chat_sessions_line": ("chat_sessions", ["line_id"], "production_lines", ["id"], "RESTRICT", "RESTRICT"),
    "fk_chat_sessions_component": ("chat_sessions", ["component_id"], "components", ["id"], "RESTRICT", "RESTRICT"),
    "fk_chat_sessions_model": ("chat_sessions", ["model_id"], "product_models", ["id"], "RESTRICT", "RESTRICT"),
    "fk_chat_sessions_variant": ("chat_sessions", ["variant_id"], "model_variants", ["id"], "RESTRICT", "RESTRICT"),
    "fk_chat_sessions_resolved": ("chat_sessions", ["resolved_problem_id"], "problems", ["id"], "SET NULL", "CASCADE"),
    "fk_chat_turns_session": ("chat_turns", ["session_id"], "chat_sessions", ["id"], "CASCADE", "CASCADE"),
}
EXPECTED_UNIQUE_CONSTRAINTS = {
    "uq_users_username": ("users", ["username"]),
    "uq_product_families_name": ("product_families", ["family_name"]),
    "uq_cycle_phases_family_number": ("cycle_phases", ["family_id", "phase_number"]),
    "uq_cycle_phases_id_family": ("cycle_phases", ["id", "family_id"]),
    "uq_assets_code": ("assets", ["code"]),
    "uq_components_code": ("legacy_components", ["code"]),
    "uq_diagnosis_sessions_conversation": ("diagnosis_sessions", ["conversation_id"]),
    "uq_diagnosis_turns_session_index": ("diagnosis_turns", ["session_id", "turn_index"]),
    "uq_usage_counters_dimensions": (
        "usage_counters",
        [
            "stat_date",
            "family_id",
            "cycle_phase_id",
            "line_asset_id",
            "station_asset_id",
            "outcome",
            "last_status",
            "last_confidence",
            "resolved_diagnostic_id",
        ],
    ),
    # --- 0007 ---
    "uq_production_lines_code": ("production_lines", ["code"]),
    "uq_stations_line_code": ("stations", ["line_id", "code"]),
    "uq_stations_id_line": ("stations", ["id", "line_id"]),
    "uq_components_line_code": ("components", ["line_id", "code"]),
    "uq_components_id_line": ("components", ["id", "line_id"]),
    "uq_product_models_name": ("product_models", ["name"]),
    "uq_model_variants_code": ("model_variants", ["code"]),
    "uq_line_variants_line_variant": ("line_variants", ["line_id", "variant_id"]),
    "uq_problem_causes_problem_position": ("problem_causes", ["problem_id", "position"]),
    "uq_cause_solutions_cause_position": ("cause_solutions", ["cause_id", "position"]),
    "uq_problem_lines_problem_line": ("problem_lines", ["problem_id", "line_id"]),
    "uq_problem_components_problem_component": ("problem_components", ["problem_id", "component_id"]),
    "uq_problem_models_problem_model": ("problem_models", ["problem_id", "model_id"]),
    "uq_problem_variants_problem_variant": ("problem_variants", ["problem_id", "variant_id"]),
    # --- 0008 ---
    "uq_chat_sessions_conversation": ("chat_sessions", ["conversation_id"]),
    "uq_chat_turns_session_index": ("chat_turns", ["session_id", "turn_index"]),
    "uq_chat_usage_counters_dimensions": (
        "chat_usage_counters",
        [
            "stat_date",
            "line_id",
            "component_id",
            "model_id",
            "variant_id",
            "outcome",
            "last_status",
            "last_confidence",
            "resolved_problem_id",
            "resolved_cause_position",
            "resolved_solution_position",
        ],
    ),
}
EXPECTED_INDEXES = {
    "idx_diagnostics_context": ("diagnostics", ["family_id", "cycle_phase_id"]),
    "idx_diagnostics_phase_family": ("diagnostics", ["cycle_phase_id", "family_id"]),
    "idx_diagnostics_created_by": ("diagnostics", ["created_by"]),
    "idx_diagnostics_component": ("diagnostics", ["component_id"]),
    "idx_assets_parent": ("assets", ["parent_id"]),
    "idx_components_asset": ("legacy_components", ["asset_id"]),
    "idx_diagnosis_sessions_started": ("diagnosis_sessions", ["started_at"]),
    "idx_diagnosis_sessions_user": ("diagnosis_sessions", ["user_id"]),
    "idx_diagnosis_sessions_family": ("diagnosis_sessions", ["family_id"]),
    "idx_diagnosis_sessions_phase": ("diagnosis_sessions", ["cycle_phase_id"]),
    "idx_diagnosis_sessions_station": ("diagnosis_sessions", ["station_asset_id"]),
    "idx_diagnosis_sessions_machine": ("diagnosis_sessions", ["machine_asset_id"]),
    "idx_diagnosis_sessions_resolved": ("diagnosis_sessions", ["resolved_diagnostic_id"]),
    "idx_diagnostics_updated_by": ("diagnostics", ["updated_by"]),
    "idx_diagnostics_history_diagnostic": ("diagnostics_history", ["diagnostic_id"]),
    "idx_diagnostics_history_user": ("diagnostics_history", ["changed_by"]),
    # --- 0007 ---
    "idx_components_station_line": ("components", ["station_id", "line_id"]),
    "idx_model_variants_model": ("model_variants", ["model_id"]),
    "idx_line_variants_variant": ("line_variants", ["variant_id"]),
    "idx_problems_created_by": ("problems", ["created_by"]),
    "idx_problems_updated_by": ("problems", ["updated_by"]),
    "idx_problem_lines_line": ("problem_lines", ["line_id"]),
    "idx_problem_components_problem_line": ("problem_components", ["problem_id", "line_id"]),
    "idx_problem_components_component_line": ("problem_components", ["component_id", "line_id"]),
    "idx_problem_models_model": ("problem_models", ["model_id"]),
    "idx_problem_variants_variant": ("problem_variants", ["variant_id"]),
    "idx_problems_history_problem": ("problems_history", ["problem_id"]),
    "idx_problems_history_user": ("problems_history", ["changed_by"]),
    # --- 0008 ---
    "idx_chat_sessions_started": ("chat_sessions", ["started_at"]),
    "idx_chat_sessions_user": ("chat_sessions", ["user_id"]),
    "idx_chat_sessions_line": ("chat_sessions", ["line_id"]),
    "idx_chat_sessions_component": ("chat_sessions", ["component_id"]),
    "idx_chat_sessions_model": ("chat_sessions", ["model_id"]),
    "idx_chat_sessions_variant": ("chat_sessions", ["variant_id"]),
    "idx_chat_sessions_resolved": ("chat_sessions", ["resolved_problem_id"]),
}
EXPECTED_CHECKS = {
    ("users", "chk_users_role"),
    ("diagnostics", "chk_diagnostics_phase_requires_family"),
    ("assets", "chk_assets_type"),
    ("diagnosis_sessions", "chk_diagnosis_sessions_outcome"),
    ("diagnosis_sessions", "chk_diagnosis_sessions_status"),
    ("diagnosis_sessions", "chk_diagnosis_sessions_confidence"),
    ("diagnostics", "chk_diagnostics_validation_status"),
    ("diagnostics_history", "chk_diagnostics_history_operation"),
    # --- 0007 ---
    ("stations", "chk_stations_position"),
    ("problems", "chk_problems_validation_status"),
    ("problem_causes", "chk_problem_causes_position"),
    ("cause_solutions", "chk_cause_solutions_position"),
    ("problems_history", "chk_problems_history_operation"),
    # --- 0008 ---
    ("chat_sessions", "chk_chat_sessions_outcome"),
    ("chat_sessions", "chk_chat_sessions_status"),
    ("chat_sessions", "chk_chat_sessions_confidence"),
}
# MySQL needs no CHECK here: the column is SMALLINT UNSIGNED.
EXPECTED_SQLITE_ONLY_CHECKS = {("cycle_phases", "chk_cycle_phases_phase_number")}

INSERT_DIAGNOSTIC = text(
    "INSERT INTO diagnostics (symptom_description, affected_component, probable_cause, "
    "recommended_solution, family_id, cycle_phase_id, created_by) "
    "VALUES ('s', 'c', 'p', 'r', :family_id, :cycle_phase_id, :created_by)"
)
INSERT_USER = text("INSERT INTO users (username, password_hash, role) VALUES (:username, 'x', :role)")
# Ids from the legacy seed: phase 1 belongs to family 1, phase 7 to family 2, phase 11 to family 3.
INCOHERENT_DIAGNOSTICS = {
    "phase-without-family": {"family_id": None, "cycle_phase_id": 1, "created_by": 1},
    "phase-of-another-family": {"family_id": 1, "cycle_phase_id": 7, "created_by": 1},
    "unknown-family": {"family_id": 99, "cycle_phase_id": None, "created_by": 1},
    "unknown-author": {"family_id": None, "cycle_phase_id": None, "created_by": 99},
}
COHERENT_DIAGNOSTICS = [
    {"family_id": None, "cycle_phase_id": None, "created_by": 1},
    {"family_id": 3, "cycle_phase_id": None, "created_by": 1},
    {"family_id": 3, "cycle_phase_id": 11, "created_by": 1},
]


# --- Helpers ----------------------------------------------------------------------------


def _head_revision() -> str:
    return ScriptDirectory(str(MIGRATIONS_DIR)).get_current_head()


def _current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _application_tables(engine: Engine) -> list[str]:
    return sorted(table for table in inspect(engine).get_table_names() if table != VERSION_TABLE)


def _legacy_rows(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Reads every row of the four v2 tables, limited to the v2 columns.

    Later revisions add columns and tables: the data a v2 database had must come out of the
    upgrade unchanged, whatever was added next to it.
    """
    with engine.connect() as connection:
        return {
            table: [
                tuple(row)
                for row in connection.execute(
                    text(f"SELECT {', '.join(sorted(LEGACY_V2_COLUMNS[table]))} FROM {table} ORDER BY id")
                )
            ]
            for table in LEGACY_TABLES
        }


def _all_rows(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Reads every row of every application table, with the columns in table order."""
    with engine.connect() as connection:
        return {
            table: [tuple(row) for row in connection.execute(text(f"SELECT * FROM {table} ORDER BY id"))]
            for table in _application_tables(engine)
        }


def _is_rejected(connection: Connection, statement: Any, values: dict[str, Any]) -> bool:
    try:
        connection.execute(statement, values)
    except CONSTRAINT_ERRORS:
        return True
    return False


def _build_legacy_database(settings: Settings, engine: Engine) -> None:
    """Turns the database into a v2 one with data, as the old schema.sql and seed files left it.

    The legacy schema file drops and recreates the four tables and the newer tables are
    dropped, so this also works on a database the migrations have already been run on.
    """
    # Tables added by later revisions did not exist in v2. Dropped first: some reference the v2
    # tables, which the legacy script drops and recreates.
    with engine.begin() as connection:
        connection.execute(text(f"DROP TABLE IF EXISTS {VERSION_TABLE}"))
        # diagnostics (a v2 table, dropped later by the legacy script) references components.
        if settings.db_backend == "mysql":
            connection.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in NEW_TABLES_CHILD_FIRST:
            connection.execute(text(f"DROP TABLE IF EXISTS {table}"))
        if settings.db_backend == "mysql":
            connection.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    scripts = [LEGACY_DIR / f"schema_{settings.db_backend}.sql", LEGACY_DIR / "seed_catalog.sql", LEGACY_DIR / "seed.sql"]
    if settings.db_backend == "sqlite":
        run_sqlite_scripts(engine, scripts)
    else:
        run_mysql_test_scripts(settings, scripts)


def _native_schema(engine: Engine) -> dict[str, Any]:
    """Describes the application tables with the database's own catalog, in a comparable form.

    MySQL: the SHOW CREATE TABLE text. SQLite: PRAGMA output, because the stored CREATE TABLE
    text depends on who wrote it (and Alembic's batch mode does not keep the constraint order).
    """
    with engine.connect() as connection:
        if engine.dialect.name == "mysql":
            return {
                table: re.sub(r" AUTO_INCREMENT=\d+", "", connection.execute(text(f"SHOW CREATE TABLE {table}")).one()[1])
                for table in _application_tables(engine)
            }
        return {table: _sqlite_table_facts(connection, table) for table in _application_tables(engine)}


def _sqlite_table_facts(connection: Connection, table: str) -> dict[str, Any]:
    """Collects what SQLite itself knows about one table."""
    indexes = []
    for _, name, unique, origin, _ in connection.execute(text(f"PRAGMA index_list({table})")):
        columns = [
            (column, collation)
            for _, _, column, _, collation, is_key in connection.execute(text(f"PRAGMA index_xinfo({name})"))
            if is_key
        ]
        # Indexes created by a UNIQUE constraint get automatic, order-dependent names: ignored.
        indexes.append((name if origin == "c" else "", unique, origin, columns))
    create_sql = connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :name"), {"name": table}
    ).scalar_one()
    return {
        # An INTEGER PRIMARY KEY is never NULL, with or without NOT NULL in its definition.
        "columns": [
            (name, type_, bool(not_null or primary_key), default, primary_key)
            for _, name, type_, not_null, default, primary_key in connection.execute(text(f"PRAGMA table_info({table})"))
        ],
        "foreign_keys": sorted(
            (referred_table, position, column, referred_column, on_update, on_delete)
            for _, position, referred_table, column, referred_column, on_update, on_delete, _ in connection.execute(
                text(f"PRAGMA foreign_key_list({table})")
            )
        ),
        "indexes": sorted(indexes, key=repr),
        "checks": sorted(
            (check["name"] or "", check["sqltext"]) for check in inspect(connection).get_check_constraints(table)
        ),
        "autoincrement": "AUTOINCREMENT" in create_sql.upper(),
    }


def _inspector_schema(engine: Engine) -> dict[str, Any]:
    """Describes the application tables as SQLAlchemy's inspector sees them (what Alembic works with)."""
    inspector = inspect(engine)

    def by_name(items: list[Any]) -> list[Any]:
        return sorted(items, key=lambda item: str(item["name"]))

    return {
        table: {
            "columns": [{**column, "type": repr(column["type"])} for column in inspector.get_columns(table)],
            "primary_key": inspector.get_pk_constraint(table),
            "foreign_keys": by_name(inspector.get_foreign_keys(table)),
            "unique_constraints": by_name(inspector.get_unique_constraints(table)),
            "check_constraints": by_name(inspector.get_check_constraints(table)),
            "indexes": by_name(inspector.get_indexes(table)),
        }
        for table in _application_tables(engine)
    }


def _describe(engine: Engine) -> dict[str, Any]:
    return {
        "revision": _current_revision(engine),
        "native": _native_schema(engine),
        "inspector": _inspector_schema(engine),
        "rows": _all_rows(engine),
    }


# --- Fixtures ---------------------------------------------------------------------------


@pytest.fixture
def new_engine(empty_engine: Engine) -> Engine:
    """A database created by the migrations alone."""
    upgrade_database(empty_engine)
    return empty_engine


@pytest.fixture
def legacy_engine(settings: Settings, empty_engine: Engine) -> Engine:
    """A v2 database with data and no alembic_version table, not yet upgraded."""
    _build_legacy_database(settings, empty_engine)
    return empty_engine


@pytest.fixture
def adopted_engine(legacy_engine: Engine) -> Engine:
    """The legacy database after the upgrade."""
    upgrade_database(legacy_engine)
    return legacy_engine


@pytest.fixture
def sqlite_legacy_engine(tmp_path: Path) -> Iterator[Engine]:
    """A legacy v2 SQLite file, for the checks that exist only on SQLite."""
    settings = get_settings().model_copy(update={"db_backend": "sqlite", "sqlite_path": str(tmp_path / "legacy.db")})
    engine = create_db_engine(settings)
    _build_legacy_database(settings, engine)
    yield engine
    engine.dispose()


# --- Without a database -----------------------------------------------------------------


def test_revisions_form_one_line_starting_at_the_baseline() -> None:
    scripts = ScriptDirectory(str(MIGRATIONS_DIR))

    assert len(scripts.get_heads()) == 1
    assert scripts.get_bases() == [BASELINE_REVISION]


def test_upgrade_never_falls_back_to_the_configured_database() -> None:
    # Safety requirement: without an explicit engine nothing is migrated (in particular, not DB_NAME).
    with pytest.raises(TypeError):
        upgrade_database()  # type: ignore[call-arg]


def test_migrations_are_read_from_the_folder_given(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    try:
        with pytest.raises(CommandError, match="missing"):
            upgrade_database(engine, migrations_dir=tmp_path / "missing")
        assert inspect(engine).get_table_names() == []
    finally:
        engine.dispose()


# --- New database -----------------------------------------------------------------------


def test_new_database_gets_the_expected_tables_and_columns(new_engine: Engine) -> None:
    inspector = inspect(new_engine)

    columns = {
        table: [(column["name"], column["nullable"]) for column in inspector.get_columns(table)]
        for table in _application_tables(new_engine)
    }

    assert columns == EXPECTED_COLUMNS
    assert all(inspector.get_pk_constraint(table)["constrained_columns"] == ["id"] for table in EXPECTED_COLUMNS)
    assert _current_revision(new_engine) == _head_revision()


def test_new_database_has_the_expected_constraints_and_indexes(settings: Settings, new_engine: Engine) -> None:
    inspector = inspect(new_engine)
    foreign_keys, unique_constraints, indexes, checks = {}, {}, {}, set()
    for table in EXPECTED_COLUMNS:
        for key in inspector.get_foreign_keys(table):
            foreign_keys[key["name"]] = (
                table,
                key["constrained_columns"],
                key["referred_table"],
                key["referred_columns"],
                key["options"].get("ondelete"),
                key["options"].get("onupdate"),
            )
        for constraint in inspector.get_unique_constraints(table):
            unique_constraints[constraint["name"]] = (table, constraint["column_names"])
        for index in inspector.get_indexes(table):
            # MySQL lists the index behind each UNIQUE constraint too.
            if not index["unique"]:
                indexes[index["name"]] = (table, index["column_names"])
        checks |= {(table, check["name"]) for check in inspector.get_check_constraints(table)}

    assert foreign_keys == EXPECTED_FOREIGN_KEYS
    assert unique_constraints == EXPECTED_UNIQUE_CONSTRAINTS
    assert indexes == EXPECTED_INDEXES
    assert checks == EXPECTED_CHECKS | (EXPECTED_SQLITE_ONLY_CHECKS if settings.db_backend == "sqlite" else set())


def test_new_database_keeps_the_rules_specific_to_its_backend(settings: Settings, new_engine: Engine) -> None:
    if settings.db_backend == "mysql":
        _assert_mysql_rules(new_engine)
    else:
        _assert_sqlite_rules(new_engine)


def _assert_mysql_rules(engine: Engine) -> None:
    inspector = inspect(engine)
    for table in EXPECTED_COLUMNS:
        options = inspector.get_table_options(table)
        assert (options["mysql_engine"], options["mysql_default charset"], options["mysql_collate"]) == (
            "InnoDB",
            "utf8mb4",
            "utf8mb4_unicode_ci",
        )
        id_column = inspector.get_columns(table)[0]
        assert id_column["type"].unsigned and id_column["autoincrement"]

    users = {column["name"]: column for column in inspector.get_columns("users")}
    assert repr(users["role"]["type"]) == "VARCHAR(collation='utf8mb4_unicode_ci', length=10)"
    phases = {column["name"]: column for column in inspector.get_columns("cycle_phases")}
    assert repr(phases["phase_number"]["type"]) == "SMALLINT(unsigned=True)"
    diagnostics = {column["name"]: column for column in inspector.get_columns("diagnostics")}
    assert diagnostics["created_at"]["default"] == "CURRENT_TIMESTAMP"
    assert diagnostics["updated_at"]["default"] == "CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"


def _assert_sqlite_rules(engine: Engine) -> None:
    with engine.connect() as connection:
        facts = {table: _sqlite_table_facts(connection, table) for table in EXPECTED_COLUMNS}
        # Foreign keys are switched off while migrating: they must be back on, and intact.
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []

    assert all(table_facts["autoincrement"] for table_facts in facts.values())
    assert ("", 1, "u", [("username", "NOCASE")]) in facts["users"]["indexes"]
    assert ("", 1, "u", [("family_name", "NOCASE")]) in facts["product_families"]["indexes"]


def test_unknown_role_is_rejected_on_a_new_database(new_engine: Engine) -> None:
    with new_engine.connect() as connection:
        assert _is_rejected(connection, INSERT_USER, {"username": "nuovo", "role": "admin"})
        assert not _is_rejected(connection, INSERT_USER, {"username": "nuovo", "role": "operator"})


def test_upgrading_a_new_database_again_changes_nothing(new_engine: Engine) -> None:
    before = _describe(new_engine)

    upgrade_database(new_engine)

    assert _describe(new_engine) == before


# --- Legacy v2 database -----------------------------------------------------------------


def test_baseline_revision_reproduces_the_legacy_schema(settings: Settings, empty_engine: Engine) -> None:
    # A legacy database is marked as "already at the baseline" without running it: that mark is
    # true only if the baseline creates the same schema the old schema.sql did.
    # Only the native description is compared: on SQLite the inspector cannot read the names
    # and rules of the foreign keys from the hand-written legacy DDL (0002 fixes that).
    upgrade_database(empty_engine, revision=BASELINE_REVISION)
    baseline = _native_schema(empty_engine)

    _build_legacy_database(settings, empty_engine)

    assert _current_revision(empty_engine) is None
    assert _native_schema(empty_engine) == baseline


def test_legacy_database_is_adopted_without_losing_rows(legacy_engine: Engine) -> None:
    rows_before = _legacy_rows(legacy_engine)
    assert {table: len(rows) for table, rows in rows_before.items()} == {
        "cycle_phases": 12,
        "diagnostics": 36,
        "product_families": 3,
        "users": 2,
    }

    upgrade_database(legacy_engine)

    assert _current_revision(legacy_engine) == _head_revision()
    assert _legacy_rows(legacy_engine) == rows_before


def test_adopted_database_has_the_schema_of_a_new_one(settings: Settings, empty_engine: Engine) -> None:
    upgrade_database(empty_engine)
    new = _describe(empty_engine)

    _build_legacy_database(settings, empty_engine)
    upgrade_database(empty_engine)
    adopted = _describe(empty_engine)

    assert adopted["rows"] != new["rows"]
    assert {**adopted, "rows": None} == {**new, "rows": None}


def test_upgrading_an_adopted_database_again_changes_nothing(adopted_engine: Engine) -> None:
    before = _describe(adopted_engine)

    upgrade_database(adopted_engine)

    assert _describe(adopted_engine) == before


def test_adopted_database_still_enforces_its_constraints(settings: Settings, adopted_engine: Engine) -> None:
    with adopted_engine.connect() as connection:
        rejected = {
            name for name, values in INCOHERENT_DIAGNOSTICS.items() if _is_rejected(connection, INSERT_DIAGNOSTIC, values)
        }
        assert rejected == set(INCOHERENT_DIAGNOSTICS)
        for values in COHERENT_DIAGNOSTICS:
            connection.execute(INSERT_DIAGNOSTIC, values)

        assert _is_rejected(connection, INSERT_USER, {"username": "nuovo", "role": "admin"})
        # Usernames stay unique regardless of case (table collation on MySQL, NOCASE on SQLite).
        assert _is_rejected(connection, INSERT_USER, {"username": "EXPERT_DEMO", "role": "operator"})
        if settings.db_backend == "sqlite":
            assert connection.execute(text("PRAGMA foreign_key_check")).all() == []


def test_adopted_database_never_hands_out_a_deleted_id_again(legacy_engine: Engine) -> None:
    # Recreating a SQLite table would restart its counter from the highest id still present
    # (users: the last row is deleted) or from zero (diagnostics: every row is deleted).
    with legacy_engine.begin() as connection:
        connection.execute(INSERT_USER, {"username": "temporaneo", "role": "operator"})
        last_user_id = connection.execute(text("SELECT MAX(id) FROM users")).scalar_one()
        last_diagnostic_id = connection.execute(text("SELECT MAX(id) FROM diagnostics")).scalar_one()
        connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": last_user_id})
        connection.execute(text("DELETE FROM diagnostics"))

    upgrade_database(legacy_engine)

    with legacy_engine.begin() as connection:
        connection.execute(INSERT_USER, {"username": "nuovo", "role": "operator"})
        connection.execute(INSERT_DIAGNOSTIC, COHERENT_DIAGNOSTICS[0])
        assert connection.execute(text("SELECT MAX(id) FROM users")).scalar_one() == last_user_id + 1
        assert connection.execute(text("SELECT MAX(id) FROM diagnostics")).scalar_one() == last_diagnostic_id + 1


# --- 0007: registry and problems ----------------------------------------------------------


def _insert(connection: Connection, sql: str, **values: Any) -> int:
    """Runs an INSERT and returns the id of the new row."""
    return int(connection.execute(text(sql), values).lastrowid)


def _registry(connection: Connection) -> dict[str, int]:
    """Two lines with a station ST01 each and a component R10 on each, plus an author and a problem.

    Returns:
        The ids, by name.
    """
    ids = {"user": _insert(connection, "INSERT INTO users (username, password_hash, role) VALUES ('esperto', 'x', 'expert')")}
    for line in ("L01", "L02"):
        ids[line] = _insert(connection, "INSERT INTO production_lines (code, name) VALUES (:code, :code)", code=line)
        ids[f"{line}-ST01"] = _insert(
            connection,
            "INSERT INTO stations (line_id, code, name, position) VALUES (:line, 'ST01', 'Avvitatura', 10)",
            line=ids[line],
        )
        ids[f"{line}-R10"] = _insert(
            connection,
            "INSERT INTO components (line_id, station_id, code, name) VALUES (:line, :station, 'R10', 'Robot')",
            line=ids[line],
            station=ids[f"{line}-ST01"],
        )
    ids["problem"] = _insert(
        connection, "INSERT INTO problems (description, created_by) VALUES ('Il robot non posiziona il pezzo', :user)", user=ids["user"]
    )
    return ids


def test_registry_codes_are_unique_within_a_line_only(new_engine: Engine) -> None:
    with new_engine.connect() as connection:
        ids = _registry(connection)  # ST01 and R10 exist on both lines: allowed

        station = text("INSERT INTO stations (line_id, code, name, position) VALUES (:line, :code, 'Altra', 20)")
        component = text("INSERT INTO components (line_id, station_id, code, name) VALUES (:line, :station, :code, 'Altro')")
        assert _is_rejected(connection, station, {"line": ids["L01"], "code": "ST01"})
        assert _is_rejected(connection, station, {"line": ids["L01"], "code": "st01"})  # case is ignored
        assert _is_rejected(connection, component, {"line": ids["L01"], "station": ids["L01-ST01"], "code": "r10"})
        assert _is_rejected(connection, text("INSERT INTO production_lines (code, name) VALUES ('l01', 'Doppia')"), {})


def test_component_stays_on_a_station_of_its_own_line(new_engine: Engine) -> None:
    with new_engine.connect() as connection:
        ids = _registry(connection)

        assert _is_rejected(
            connection,
            text("INSERT INTO components (line_id, station_id, code, name) VALUES (:line, :station, 'R99', 'Robot')"),
            {"line": ids["L02"], "station": ids["L01-ST01"]},
        )


def test_component_can_be_flagged_only_with_its_line(new_engine: Engine) -> None:
    flag_component = text("INSERT INTO problem_components (problem_id, line_id, component_id) VALUES (:problem, :line, :component)")
    with new_engine.connect() as connection:
        ids = _registry(connection)
        values = {"problem": ids["problem"], "line": ids["L01"], "component": ids["L01-R10"]}

        assert _is_rejected(connection, flag_component, values)  # line L01 not flagged
        connection.execute(text("INSERT INTO problem_lines (problem_id, line_id) VALUES (:problem, :line)"), values)
        # The component of L02 cannot be passed off as a component of L01.
        assert _is_rejected(connection, flag_component, {**values, "component": ids["L02-R10"]})
        assert not _is_rejected(connection, flag_component, values)


def test_removing_a_line_flag_or_a_problem_removes_what_depends_on_it(new_engine: Engine) -> None:
    with new_engine.connect() as connection:
        ids = _registry(connection)
        problem = {"problem": ids["problem"]}
        cause = _insert(connection, "INSERT INTO problem_causes (problem_id, position, description) VALUES (:problem, 1, 'c')", **problem)
        connection.execute(text("INSERT INTO cause_solutions (cause_id, position, description) VALUES (:cause, 1, 's')"), {"cause": cause})
        connection.execute(text("INSERT INTO problem_lines (problem_id, line_id) VALUES (:problem, :line)"), {**problem, "line": ids["L01"]})
        connection.execute(
            text("INSERT INTO problem_components (problem_id, line_id, component_id) VALUES (:problem, :line, :component)"),
            {**problem, "line": ids["L01"], "component": ids["L01-R10"]},
        )

        connection.execute(text("DELETE FROM problem_lines WHERE problem_id = :problem"), problem)
        assert connection.execute(text("SELECT COUNT(*) FROM problem_components")).scalar_one() == 0

        connection.execute(text("DELETE FROM problems WHERE id = :problem"), problem)
        for table in ("problem_causes", "cause_solutions", "problem_lines"):
            assert connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one() == 0


def test_problem_values_outside_the_rules_are_rejected(new_engine: Engine) -> None:
    with new_engine.connect() as connection:
        ids = _registry(connection)

        assert _is_rejected(
            connection, text("INSERT INTO problems (description, validation_status, created_by) VALUES ('p', 'ok', :user)"), {"user": ids["user"]}
        )
        assert _is_rejected(
            connection,
            text("INSERT INTO problem_causes (problem_id, position, description) VALUES (:problem, 0, 'c')"),
            {"problem": ids["problem"]},
        )
        assert _is_rejected(
            connection,
            text("INSERT INTO stations (line_id, code, name, position) VALUES (:line, 'ST09', 's', -1)"),
            {"line": ids["L01"]},
        )


def test_new_database_has_no_plant_until_the_installation(new_engine: Engine) -> None:
    with new_engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM plant")).scalar_one() == 0


def test_database_of_version_2_1_keeps_plant_and_old_rows(settings: Settings, empty_engine: Engine) -> None:
    upgrade_database(empty_engine, revision="0006_users_active")
    with empty_engine.begin() as connection:
        user = _insert(connection, "INSERT INTO users (username, password_hash, role) VALUES ('esperto', 'x', 'expert')")
        plant = _insert(connection, "INSERT INTO assets (asset_type, code, name) VALUES ('plant', 'STAB1', 'Stabilimento Nord')")
        line = _insert(connection, "INSERT INTO assets (parent_id, asset_type, code, name) VALUES (:p, 'line', 'L1', 'Linea 1')", p=plant)
        component = _insert(connection, "INSERT INTO components (asset_id, code, name) VALUES (:line, 'C1', 'Pinza')", line=line)
        _insert(
            connection,
            "INSERT INTO diagnostics (symptom_description, affected_component, probable_cause, recommended_solution, "
            "created_by, component_id) VALUES ('s', 'c', 'p', 'r', :user, :component)",
            user=user,
            component=component,
        )

    upgrade_database(empty_engine)

    with empty_engine.connect() as connection:
        assert connection.execute(text("SELECT code, name FROM plant")).all() == [("STAB1", "Stabilimento Nord")]
        assert connection.execute(text("SELECT id, code FROM legacy_components")).all() == [(component, "C1")]
        assert connection.execute(text("SELECT component_id FROM diagnostics")).scalar_one() == component
        # The old line is not carried over: the new registry starts empty.
        assert connection.execute(text("SELECT COUNT(*) FROM production_lines")).scalar_one() == 0
        if settings.db_backend == "sqlite":
            assert connection.execute(text("PRAGMA foreign_key_check")).all() == []


# --- Databases that are refused -----------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("DROP TABLE diagnostics", "only part of the Dedalo v2 tables"),
        ("CREATE TABLE base_diagnostics (id INTEGER PRIMARY KEY)", "Dedalo v1 tables"),
        ("ALTER TABLE users ADD COLUMN nickname VARCHAR(20)", "does not have the Dedalo v2 columns"),
    ],
    ids=["partial-v2", "v1-tables", "unexpected-column"],
)
def test_database_that_is_not_v2_is_refused_and_left_untouched(legacy_engine: Engine, change: str, message: str) -> None:
    with legacy_engine.begin() as connection:
        connection.execute(text(change))
    before = _describe(legacy_engine)

    with pytest.raises(UnsupportedDatabaseError, match=message):
        upgrade_database(legacy_engine)

    # Not marked with a revision it does not have: no version table, nothing changed.
    assert VERSION_TABLE not in inspect(legacy_engine).get_table_names()
    assert _describe(legacy_engine) == before


def test_sqlite_database_with_broken_references_is_refused_and_rolled_back(sqlite_legacy_engine: Engine) -> None:
    # A plain sqlite3 connection does not enforce foreign keys: the only way to store an orphan row.
    raw = sqlite3.connect(sqlite_legacy_engine.url.database)
    raw.execute(
        "INSERT INTO diagnostics (symptom_description, affected_component, probable_cause, recommended_solution, created_by) "
        "VALUES ('s', 'c', 'p', 'r', 99)"
    )
    raw.commit()
    raw.close()
    before = _describe(sqlite_legacy_engine)

    with pytest.raises(UnsupportedDatabaseError, match="foreign_key_check"):
        upgrade_database(sqlite_legacy_engine)

    # One transaction: neither the version table nor the recreated tables were kept.
    assert VERSION_TABLE not in inspect(sqlite_legacy_engine).get_table_names()
    assert _describe(sqlite_legacy_engine) == before
    with sqlite_legacy_engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1


# --- Command line -------------------------------------------------------------------------


def test_command_line_migrates_the_database_of_the_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # "alembic upgrade head" passes no connection: env.py must take the database from the settings.
    # The settings are pointed to a throwaway SQLite file through the environment.
    database = tmp_path / "command_line.db"
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(database))
    get_settings.cache_clear()
    try:
        # Never go on if the override did not take effect: the command would reach DB_NAME.
        assert get_settings().database_url().database == str(database)
        command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    finally:
        get_settings.cache_clear()

    engine = create_engine(f"sqlite:///{database}")
    try:
        assert _application_tables(engine) == sorted(EXPECTED_COLUMNS)
        assert _current_revision(engine) == _head_revision()
    finally:
        engine.dispose()


def test_migrate_script_adopts_a_legacy_database_where_bare_alembic_fails(
    monkeypatch: pytest.MonkeyPatch, sqlite_legacy_engine: Engine
) -> None:
    # migrate.py is the documented command for servers and development databases: unlike
    # "alembic upgrade head", it must recognize a database created by the old schema.sql.
    database = sqlite_legacy_engine.url.database
    rows_before = _legacy_rows(sqlite_legacy_engine)
    sqlite_legacy_engine.dispose()
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", database)
    get_settings.cache_clear()
    try:
        # Never go on if the override did not take effect: the commands would reach DB_NAME.
        assert get_settings().database_url().database == database
        with pytest.raises(OperationalError, match="already exists"):
            command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")

        assert migrate.main() == 0
        assert migrate.main() == 0  # second run: nothing to do
    finally:
        get_settings.cache_clear()

    assert _current_revision(sqlite_legacy_engine) == _head_revision()
    assert _legacy_rows(sqlite_legacy_engine) == rows_before


def test_migrate_script_refuses_a_v1_database_with_exit_code_1(
    monkeypatch: pytest.MonkeyPatch, sqlite_legacy_engine: Engine
) -> None:
    with sqlite_legacy_engine.begin() as connection:
        connection.execute(text("CREATE TABLE base_diagnostics (id INTEGER PRIMARY KEY)"))
    database = sqlite_legacy_engine.url.database
    sqlite_legacy_engine.dispose()
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", database)
    get_settings.cache_clear()
    try:
        assert get_settings().database_url().database == database
        assert migrate.main() == 1
    finally:
        get_settings.cache_clear()

    assert _current_revision(sqlite_legacy_engine) is None
