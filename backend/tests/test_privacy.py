from app.privacy import mask_pii
def test_masks_phone_and_email():
    result=mask_pii("Call 9876543210 or mail a@b.com")
    assert "9876543210" not in result and "a@b.com" not in result
