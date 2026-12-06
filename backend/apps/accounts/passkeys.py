"""
Passkeys (WebAuthn) as the second step of staff sign-in (auth plan A4), using the `webauthn` package (py_webauthn).

* The relying party is CivicPulse's own address (WEBAUTHN_RP_ID, default: the host of FRONTEND_URL). A passkey made
  for it cannot be used on a look-alike site, so phishing does not work against it.
* User verification is required (fingerprint, face or device PIN), so a passkey is two factors in itself:
  something you have (the phone) and something you are or know.
* Challenges are random, single use and valid 5 minutes (kept in the shared cache, never sent back by the client
  as proof). Only the public key is stored; the private key never leaves the person's device.
"""

import hashlib
import hmac
import json
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

CHALLENGE_S = 300
REG_KEY = "civicpulse:webauthn:reg:{}"
AUTH_KEY = "civicpulse:webauthn:auth:{}"


class PasskeyError(Exception):
    pass


def rp_id():
    return settings.WEBAUTHN_RP_ID or urlparse(settings.FRONTEND_URL).hostname


def origins():
    if settings.WEBAUTHN_ORIGINS:
        return list(settings.WEBAUTHN_ORIGINS)
    u = urlparse(settings.FRONTEND_URL)
    return [f"{u.scheme}://{u.netloc}"]


def _user_handle(user):
    """An opaque id for the authenticator (WebAuthn asks for no personal data here)."""
    return hmac.new(settings.SECRET_KEY.encode(), f"passkey-user:{user.pk}".encode(), hashlib.sha256).digest()[:16]


def _descriptors(user):
    from webauthn.helpers import base64url_to_bytes
    from webauthn.helpers.structs import AuthenticatorTransport, PublicKeyCredentialDescriptor

    out = []
    for p in user.passkeys.all():
        transports = []
        for t in p.transports or []:
            try:
                transports.append(AuthenticatorTransport(t))
            except ValueError:
                pass
        out.append(PublicKeyCredentialDescriptor(id=base64url_to_bytes(p.credential_id), transports=transports or None))
    return out


def registration_options(user):
    from webauthn import generate_registration_options, options_to_json
    from webauthn.helpers.structs import (
        AuthenticatorSelectionCriteria,
        ResidentKeyRequirement,
        UserVerificationRequirement,
    )

    options = generate_registration_options(
        rp_id=rp_id(), rp_name="CivicPulse (GVMC)", user_id=_user_handle(user), user_name=user.email,
        user_display_name=user.full_name or user.email, exclude_credentials=_descriptors(user), timeout=120_000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED))
    cache.set(REG_KEY.format(user.pk), options.challenge, CHALLENGE_S)
    return json.loads(options_to_json(options))


def register(user, credential, name):
    """Check the browser's answer to registration_options() and keep the new passkey."""
    from webauthn import verify_registration_response
    from webauthn.helpers import bytes_to_base64url

    from .models import Passkey

    challenge = cache.get(REG_KEY.format(user.pk))
    cache.delete(REG_KEY.format(user.pk))
    if not challenge:
        raise PasskeyError("This request expired. Please try adding the passkey again.")
    try:
        v = verify_registration_response(credential=credential, expected_challenge=challenge, expected_rp_id=rp_id(),
                                         expected_origin=origins(), require_user_verification=True)
    except Exception as exc:  # the library raises several types; all mean "not accepted"
        raise PasskeyError(f"The passkey could not be checked ({exc.__class__.__name__}).") from exc
    cred_id = bytes_to_base64url(v.credential_id)
    if Passkey.objects.filter(credential_id=cred_id).exists():
        raise PasskeyError("This passkey is already registered.")
    data = credential if isinstance(credential, dict) else json.loads(credential)
    transports = [t for t in (data.get("response", {}).get("transports") or []) if isinstance(t, str)][:5]
    return Passkey.objects.create(
        user=user, credential_id=cred_id, public_key=v.credential_public_key, sign_count=v.sign_count,
        name=(name or "Passkey").strip()[:60], transports=transports, backed_up=bool(v.credential_backed_up),
        created_at=timezone.now())


def authentication_options(user):
    from webauthn import generate_authentication_options, options_to_json
    from webauthn.helpers.structs import UserVerificationRequirement

    if not user.passkeys.exists():
        raise PasskeyError("No passkey is set up for this account.")
    options = generate_authentication_options(rp_id=rp_id(), allow_credentials=_descriptors(user), timeout=120_000,
                                              user_verification=UserVerificationRequirement.REQUIRED)
    cache.set(AUTH_KEY.format(user.pk), options.challenge, CHALLENGE_S)
    return json.loads(options_to_json(options))


def authenticate(user, credential):
    """Check a passkey signature for `user`. Returns the Passkey used."""
    from webauthn import verify_authentication_response

    challenge = cache.get(AUTH_KEY.format(user.pk))
    cache.delete(AUTH_KEY.format(user.pk))
    if not challenge:
        raise PasskeyError("This sign-in expired. Please try again.")
    data = credential if isinstance(credential, dict) else json.loads(credential or "{}")
    passkey = user.passkeys.filter(credential_id=str(data.get("id", ""))).first()
    if passkey is None:
        raise PasskeyError("This passkey does not belong to this account.")
    try:
        v = verify_authentication_response(
            credential=data, expected_challenge=challenge, expected_rp_id=rp_id(), expected_origin=origins(),
            credential_public_key=bytes(passkey.public_key), credential_current_sign_count=passkey.sign_count,
            require_user_verification=True)
    except Exception as exc:
        raise PasskeyError(f"The passkey could not be checked ({exc.__class__.__name__}).") from exc
    passkey.sign_count, passkey.last_used_at = v.new_sign_count, timezone.now()
    passkey.save(update_fields=["sign_count", "last_used_at"])
    return passkey
