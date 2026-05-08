from services.auth import authenticate_user


def test_auth_success() -> None:
    assert authenticate_user("demo", "secret")
