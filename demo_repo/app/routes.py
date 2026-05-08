from services.user import load_user_profile


def register_routes() -> None:
    load_user_profile("demo")
