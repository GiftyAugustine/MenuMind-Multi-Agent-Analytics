"""Create all MenuMind tables in PostgreSQL.

Run from the project folder:  python -m db.init_db
"""
from db.database import engine
from db.models import Base


def main() -> None:
    Base.metadata.create_all(engine)  # creates only the tables that don't exist yet
    print("Tables ready:", ", ".join(sorted(Base.metadata.tables)))


if __name__ == "__main__":
    main()
