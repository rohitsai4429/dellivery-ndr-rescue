from app.core.customer_auth import hash_customer_password, verify_customer_password


def test_customer_password_hash_uses_salted_slow_hash():
    encoded = hash_customer_password("DemoPass01!")

    assert encoded.startswith("pbkdf2_sha256$")
    assert verify_customer_password("DemoPass01!", encoded) == (True, False)
    assert verify_customer_password("wrong-password", encoded) == (False, False)
    assert hash_customer_password("DemoPass01!") != encoded


def test_legacy_customer_hash_is_verified_and_marked_for_upgrade():
    import hashlib

    legacy = hashlib.sha256(b"DemoPass01!").hexdigest()

    assert verify_customer_password("DemoPass01!", legacy) == (True, True)
    assert verify_customer_password("wrong-password", legacy) == (False, False)


def test_missing_customer_uses_the_same_upgrade_path_without_accepting_password():
    assert verify_customer_password("DemoPass01!", None) == (False, False)
