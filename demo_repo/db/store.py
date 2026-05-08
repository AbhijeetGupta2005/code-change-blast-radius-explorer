def fetch_user_record(username: str) -> dict | None:
    users = {
        "demo": {"username": "demo", "role": "admin"},
        "guest": {"username": "guest", "role": "viewer"},
    }
    return users.get(username)
