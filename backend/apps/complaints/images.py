"""Checks and re-encodes uploaded photos: JPEG/PNG/WebP only, ≤5 MB, longest side ≤1600 px, metadata removed."""

import io

from django.core.files.base import ContentFile
from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_SIDE = 1600
ALLOWED = {"JPEG", "PNG", "WEBP", "MPO"}


class PhotoError(ValueError):
    pass


def read_exif(img):
    """Camera time and GPS from the photo, if present (used for evidence checks in phase B5)."""
    exif = img.getexif()
    if not exif:
        return {}
    tags = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
    # DateTimeOriginal (when the shutter fired) lives in the Exif sub-IFD; DateTime is the fallback
    original = exif.get_ifd(ExifTags.IFD.Exif).get(36867)
    info = {"taken_at": original or tags.get("DateTime")}
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    if gps:
        def deg(v):
            d, m, s = (float(x) for x in v)
            return d + m / 60 + s / 3600

        try:
            lat, lng = deg(gps[2]), deg(gps[4])
            info["lat"] = -lat if gps.get(1) == "S" else lat
            info["lng"] = -lng if gps.get(3) == "W" else lng
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            pass
    return {k: v for k, v in info.items() if v is not None}


def process_photo(upload, name_hint="photo", max_bytes=MAX_BYTES):
    """Return (ContentFile with a clean JPEG, exif dict). Raises PhotoError with a readable message."""
    if upload.size > max_bytes:
        raise PhotoError(f"Photo is larger than {max_bytes // (1024 * 1024)} MB.")
    from apps.core.virus import UploadRejected, scan  # phase P7: ClamAV, when configured

    try:
        scan(upload, "photo")
    except UploadRejected as exc:
        raise PhotoError(str(exc)) from exc
    try:
        img = Image.open(upload)
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise PhotoError("That file is not an image we can read. Use a JPG or PNG.") from exc
    if img.format not in ALLOWED:
        raise PhotoError(f"{img.format} images are not accepted. Use a JPG or PNG.")

    exif = read_exif(img)
    img = ImageOps.exif_transpose(img).convert("RGB")  # apply camera rotation, drop alpha
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)  # saving without exif= removes location metadata
    return ContentFile(out.getvalue(), name=f"{name_hint}.jpg"), exif


def exif_time(value, tz):
    """'2026:11:21 15:04:05' (camera local time) → aware datetime, or None."""
    from datetime import datetime

    try:
        return datetime.strptime(str(value).strip(), "%Y:%m:%d %H:%M:%S").replace(tzinfo=tz)
    except (TypeError, ValueError):
        return None
