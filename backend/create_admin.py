"""Create an admin account from the terminal. Run it once to get the first login."""

from getpass import getpass

from pydantic import ValidationError

from database import Base, create_database_engine, get_database_url
from restaurants import RestaurantMenuRepository
from users import Role, UserInput, UsernameTaken, UserRepository


def main() -> None:
    try:
        user = UserInput(
            name=input("Name: "),
            username=input("Username: "),
            password=getpass("Password (8+ characters): "),
            role=Role.ADMIN,
        )
    except ValidationError as error:
        raise SystemExit("\n".join(f"{e['loc'][0]}: {e['msg']}" for e in error.errors()))

    engine = create_database_engine(get_database_url())
    try:
        Base.metadata.create_all(engine)
        created = UserRepository(engine, RestaurantMenuRepository(engine)).create_user(user)
    except UsernameTaken as error:
        raise SystemExit(str(error))
    finally:
        engine.dispose()
    print(f"Admin '{created.username}' created.")


if __name__ == "__main__":
    main()
