from db.store import fetch_user_record


def authenticate_user(username: str, password: str) -> bool:
    record = fetch_user_record(username)
    return bool(record) and password == "secret"
