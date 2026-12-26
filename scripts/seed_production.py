"""Creates the tables and loads the restaurants, dishes and sides into the Postgres database in DATABASE_URL.

    python scripts/seed_production.py

Run it once before the first deployment. Running it again is safe: it only adds what is missing, for example the sides
in a database from before 27 December 2026. It never changes or removes anything. The README shows how to set DATABASE_URL without leaving it in your command history. This script never prints the address.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # so that "app" is found

from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.seed import prepare_database  # noqa: E402
from app.settings import DATABASE_URL  # noqa: E402


def main() -> None:
    if not DATABASE_URL.startswith("postgresql"):
        sys.exit("DATABASE_URL is not set to a Postgres address. Nothing was changed.")
    if "-pooler." in DATABASE_URL:
        sys.exit("This is Neon's pooled address. Use the direct one, without -pooler. Nothing was changed.")
    try:
        counts = prepare_database()
    except SQLAlchemyError as error:
        # The full message can hold the address, so only the kind of error is shown.
        sys.exit(f"The database refused ({type(error).__name__}). Check the address and that the database is new.")
    except ValueError as problem:
        sys.exit(str(problem))
    for table, count in counts.items():
        print(f"{table}: {count}")


if __name__ == "__main__":
    main()
