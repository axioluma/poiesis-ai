"""
CLI script to setup or migrate the SQLite database.
Usage:
    python scripts/setup_db.py
"""
import sys
from pathlib import Path

# Add src directory to path if running directly as script
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from poiesis.config import settings
from poiesis.database.migrations import run_migrations


def main() -> None:
    print(f"🚀 Running database migrations for: {settings.SQLITE_PATH}")
    applied = run_migrations(settings.SQLITE_PATH)
    if applied:
        print(f"✅ Successfully applied {len(applied)} migration(s):")
        for m in applied:
            print(f"   - {m}")
    else:
        print("✨ Database is already up to date. No pending migrations.")


if __name__ == "__main__":
    main()
