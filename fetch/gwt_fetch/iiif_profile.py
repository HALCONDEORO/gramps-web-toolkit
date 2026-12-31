"""What one info.json says its Image API can do, read before a size or a format is asked for.

A level 0 server serves `full` and nothing else; a level 1 server takes `w,`; a level 2 server also
takes an exact box (`w,h`) and a box that fits inside another (`!w,h`). Asking a level 0 server for a
width is a 400 that looks like a missing page, so the profile decides the request, not the other way
round. The formats a server declares (`preferredFormats`, `extraFormats`) decide the extension the
same way: a JPEG is the smaller ask, a PNG is what a faint stroke survives, and a server that declares
neither is asked for a JPEG, which every Image API serves.
"""
from __future__ import annotations

LEVEL_FEATURES = {  # what each compliance level adds to the sizes a request may name
    0: {"full"},
    1: {"full", "sizeByW", "sizeByH"},
    2: {"full", "sizeByW", "sizeByH", "sizeByWh", "sizeByConfinedWh", "sizeByPct"},
}
FORMATS = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp",
           "image/tiff": "tif", "image/gif": "gif"}


def level(info: dict) -> int:
    """The compliance level an info.json declares: `level2`, a URL ending in it, or a list of features.

    A profile that names no level is read as level 2 when it lists the size features, and as level 1
    otherwise: a server that answers `w,` is commoner than one that answers only `full`, and a
    level 0 server that is asked for a width says so with a 400 the caller reports.
    """
    profile = (info or {}).get("profile")
    if isinstance(profile, str):
        for n in (2, 1, 0):
            if f"level{n}" in profile:
                return n
        return 1
    if isinstance(profile, list) and profile:
        features = {f for f in profile[1:] if isinstance(f, str)}
        for n in (2, 1, 0):
            if LEVEL_FEATURES[n] <= features:
                return n
        return 1
    return 1


def size_param(info: dict, width: int) -> str:
    """The `size` segment that asks for `width` pixels wide, in the form this server accepts.

    Level 2 gets `!width,width`, the confined box: the image keeps its shape and no side is above
    `width`, so a page wider than tall comes back exactly `width` wide. Level 1 gets `width,`. Level 0
    gets `full`, since a width is a request it does not serve.
    """
    if width < 1:
        raise ValueError(f"a width is a positive number of pixels, not {width}")
    declared = level(info)
    if declared >= 2:
        return f"!{width},{width}"
    if declared == 1:
        return f"{width},"
    return "full"


def formats(info: dict) -> list[str]:
    """The extensions this server declares, best first: `preferredFormats`, then `extraFormats`."""
    out = []
    for key in ("preferredFormats", "extraFormats"):
        for name in (info or {}).get(key) or []:
            ext = FORMATS.get(str(name).strip().lower())
            if ext and ext not in out:
                out.append(ext)
    return out


def format_for(info: dict, want: str = "auto") -> str:
    """The extension to ask for: `jpg` for the smaller ask, `png` when sharpness is wanted.

    `want` is `auto` (JPEG when the server declares it or declares nothing, else its first format),
    `jpg` or `png`. A `png` the server does not declare falls back to what it does declare, because an
    extension it never lists comes back as a 400 or, worse, as a JPEG with a PNG name.
    """
    declared = formats(info)
    if want == "png":
        return "png" if "png" in declared else (declared[0] if declared else "jpg")
    if want in ("jpg", "jpeg"):
        return "jpg" if "jpg" in declared or not declared else declared[0]
    if not declared:
        return "jpg"
    return "jpg" if "jpg" in declared else declared[0]
