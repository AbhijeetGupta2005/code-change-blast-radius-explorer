from services.user import load_user_profile


def test_user_profile_exists() -> None:
    assert load_user_profile("demo") is not None
