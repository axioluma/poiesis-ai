"""
Migration runner for applying versioned SQL migrations to the SQLite database.
"""
from pathlib import Path
import sqlite3
from typing import List
from poiesis.observability.logging import get_logger

logger = get_logger("database.migrations")

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def ensure_migration_table(conn: sqlite3.Connection) -> None:
    """Ensure the schema_migrations table exists."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """
    )
    conn.commit()


def get_applied_migrations(conn: sqlite3.Connection) -> set[str]:
    """Retrieve set of migration version names already applied."""
    cursor = conn.execute("SELECT version FROM schema_migrations;")
    return {row[0] for row in cursor.fetchall()}


def run_migrations(db_path: Path) -> List[str]:
    """
    Run all pending .sql migrations found in migrations directory in alphabetical order.
    
    Args:
        db_path: Path to the SQLite database file.
        
    Returns:
        List of newly applied migration filenames.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    
    # Enforce foreign keys and WAL mode on migration connection
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")

    ensure_migration_table(conn)
    applied = get_applied_migrations(conn)

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    newly_applied = []

    for file_path in migration_files:
        version = file_path.name
        if version not in applied:
            logger.info("Applying migration", version=version)
            sql_content = file_path.read_text(encoding="utf-8")
            
            # Execute migration in transaction
            with conn:
                conn.executescript(sql_content)
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, datetime('now'));",
                    (version,),
                )
            newly_applied.append(version)
            logger.info("Successfully applied migration", version=version)

    conn.close()
    return newly_applied
