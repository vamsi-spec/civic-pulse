"""
Visible captcha for the public forms (sign-in, SMS code request, registration, password reset), as on government
portals. Two forms of the same challenge, so nobody is shut out (GIGW / WCAG 2.1):

* an image of 5 distorted characters (no look-alikes such as 0/O, 1/I), drawn by the server with Pillow;
* a text question ("What is 7 plus 4?") for screen readers and people who cannot read the image.

    GET /api/auth/captcha/            -> {id, image (data: URL), question}
    the form sends {captchaId, captcha}   (either the characters or the answer to the question)

The answer is kept only as a hash in the shared cache for 10 minutes, and a challenge works once: right or wrong,
the next try needs a new one. With CAPTCHA_REQUIRED off (tests, a laptop run) the check is skipped.
"""

import base64
import hashlib
import io
import random
import secrets

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.exceptions import APIException

TTL_S = 600
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
KEY = "civicpulse:captcha:{}"


class CaptchaProblem(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "captcha"

    def __init__(self, data):
        # keep the values as they are: DRF would turn every value (True, lists of numbers) into text
        super().__init__()
        self.detail = data


def _digest(text):
    return hashlib.sha256(str(text).strip().upper().replace(" ", "").encode()).hexdigest()


def _image(text):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    rnd = random.Random(secrets.randbits(64))  # noqa: S311 - drawing noise only, the text itself is from secrets
    width, height = 180, 64
    img = Image.new("RGB", (width, height), (241, 245, 249))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=38)
    except TypeError:  # very old Pillow without scalable default font
        font = ImageFont.load_default()
    for _ in range(6):  # lines behind the text
        draw.line([(rnd.randint(0, width), rnd.randint(0, height)), (rnd.randint(0, width), rnd.randint(0, height))],
                  fill=(rnd.randint(120, 180),) * 3, width=2)
    x = 12
    for ch in text:
        glyph = Image.new("RGBA", (44, 56), (0, 0, 0, 0))
        ImageDraw.Draw(glyph).text((6, 4), ch, font=font, fill=(15, 23, 42))
        glyph = glyph.rotate(rnd.uniform(-25, 25), resample=Image.BICUBIC, expand=False)
        img.paste(glyph, (x, rnd.randint(0, 10)), glyph)
        x += 32
    for _ in range(180):  # dots in front
        draw.point((rnd.randint(0, width - 1), rnd.randint(0, height - 1)), fill=(rnd.randint(60, 160),) * 3)
    img = img.filter(ImageFilter.SMOOTH)
    out = io.BytesIO()
    img.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def create():
    text = "".join(secrets.choice(ALPHABET) for _ in range(5))
    a, b = secrets.choice(list(WORDS)), secrets.choice(list(WORDS))
    cid = secrets.token_urlsafe(16)
    cache.set(KEY.format(cid), {"text": _digest(text), "sum": _digest(a + b)}, TTL_S)
    return {"id": cid, "image": _image(text), "question": f"What is {WORDS[a]} plus {WORDS[b]}? (Type the number.)",
            "expiresIn": TTL_S}


def check(request):
    """Raise CaptchaProblem (with a fresh challenge) unless the request carries a correct, unused answer."""
    if not settings.CAPTCHA_REQUIRED:
        return
    cid = str(request.data.get("captchaId", ""))[:64]
    answer = str(request.data.get("captcha", ""))[:20]
    stored = cache.get(KEY.format(cid)) if cid else None
    if stored:
        cache.delete(KEY.format(cid))  # one try per challenge
    if stored and answer and _digest(answer) in (stored["text"], stored["sum"]):
        return
    raise CaptchaProblem({"detail": "Please type the characters in the picture (or answer the question) again."
                          if cid else "Please complete the captcha.",
                          "code": "captcha_wrong" if cid else "captcha_required", "captcha": create()})
