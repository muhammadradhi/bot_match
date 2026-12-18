from app.core.security import generate_otp, hash_otp, verify_otp_hash


def test_generated_otp_is_six_digits() -> None:
    for _ in range(50):
        otp = generate_otp()
        assert len(otp) == 6
        assert otp.isdigit()


def test_otp_hash_is_keyed_and_verifiable() -> None:
    otp = "123456"
    secret = "test-secret-key-0123456789abcdef"
    digest = hash_otp(secret, 7, otp)
    assert digest != otp
    assert len(digest) == 64
    assert verify_otp_hash(secret, 7, otp, digest)
    assert not verify_otp_hash(secret, 7, "654321", digest)
    assert not verify_otp_hash(secret, 8, otp, digest)
    assert not verify_otp_hash("another-secret-key-0123456789", 7, otp, digest)
