from app.routes import register_routes
from services.auth import authenticate_user


def start() -> None:
    register_routes()
    authenticate_user("demo", "secret")


if __name__ == "__main__":
    start()
