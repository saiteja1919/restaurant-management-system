"""Migrate legacy photos or retry Cloudinary cleanup using the configured database."""
import argparse

import receipt_storage  # Load backend environment before resolving DATABASE_URL.
from database import Base, create_database_engine, get_database_url
from expenses import ExpenseRepository, migrate_expense_reports
from restaurants import RestaurantMenuRepository
from users import UserRepository


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["migrate", "cleanup"])
    args = parser.parse_args()
    engine = create_database_engine(get_database_url())
    try:
        Base.metadata.create_all(engine)
        migrate_expense_reports(engine)
        users = UserRepository(engine, RestaurantMenuRepository(engine))
        repository = ExpenseRepository(engine, users)
        if args.action == "migrate":
            print(f"Migrated receipt photos: {repository.migrate_receipt_photos()}")
        print(f"Deleted queued assets: {repository.retry_receipt_deletions(limit=100)}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
