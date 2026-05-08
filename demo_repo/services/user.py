from db.store import fetch_user_record


def load_user_profile(username: str) -> dict | None:
    return fetch_user_record(username)
