from cubepath.models.alerts import Notificator, NotificatorSecretRotation


def test_signing_secret_is_not_in_repr():
    n = Notificator.from_dict({"id": "n1", "type": "signed_webhook", "signing_secret": "whsec_topsecret"})
    r = NotificatorSecretRotation.from_dict({"id": "n1", "type": "signed_webhook", "signing_secret": "whsec_other"})
    assert n.signing_secret == "whsec_topsecret" and r.signing_secret == "whsec_other"
    assert "whsec_topsecret" not in repr(n) and "whsec_topsecret" not in str(n)
    assert "whsec_other" not in repr(r) and "whsec_other" not in str(r)
