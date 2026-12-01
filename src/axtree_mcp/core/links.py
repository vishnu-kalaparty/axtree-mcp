"""Why an address needs a look before it opens. Data can leave inside an address."""

import ipaddress
import string
from urllib.parse import urlsplit


def risk(url: str, page_host: str | None) -> str | None:
    """The reason the address needs a look, or None: a query or fragment, a long or encoded path,
    this computer or a private network, or another site than the page in front."""
    if "?" in url or "#" in url:
        return "it carries a query or fragment"
    try:
        u = urlsplit(url)
        host = (u.hostname or "").strip(".")
    except ValueError:
        return "it cannot be read as an address"
    if len(u.path) > 60 or any(_looks_random(seg) for seg in u.path.split("/")):
        return "its path is long or looks encoded"
    if is_local(host):
        return "it points at this computer or a private network"
    if page_host is None or host != page_host.lower().strip("."):
        return "it opens another site than the page in front"
    return None


_SECOND_LEVEL = frozenset({"co", "com", "org", "net", "ac", "gov", "edu"})


def site_name(url: str) -> str | None:
    """The main name of an address's site: slack for app.slack.com, notion for notion.so. None for
    this computer, a number, or an address that cannot be read.
    shortcut: a short list of second-level labels (co.uk), upgrade to a public-suffix list."""
    try:
        host = (urlsplit(url).hostname or "").strip(".").lower()
    except ValueError:
        return None
    labels = host.split(".")
    if len(labels) < 2 or is_local(host) or all(p.isdigit() for p in labels):
        return None
    if len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        return labels[-3]
    return labels[-2]


def _looks_random(seg: str) -> bool:
    """A segment of 20+ characters that is hex or a UUID, or has a 12+ character run (between - and
    _) that mixes letters and digits or has hardly any vowels: base64, tokens, hashes. A hyphenated
    title made of words is not."""
    if len(seg) < 20:
        return False
    if all(c in string.hexdigits for c in seg if c not in "-_"):
        return True
    for tok in seg.replace("_", "-").split("-"):
        if len(tok) >= 12:
            letters, digits = sum(c.isalpha() for c in tok), sum(c.isdigit() for c in tok)
            vowels = sum(c in "aeiou" for c in tok.lower())
            if (letters and digits) or vowels / len(tok) < 0.2:
                return True
    return False


def is_local(host: str) -> bool:
    """Loopback, link-local and private hosts: localhost, *.local, 127/8, 10/8, 172.16/12,
    192.168/16, 169.254/16, ::1, fe80::/10 and fc00::/7. A number in any form the system accepts
    (2130706433, 0x7f.1) counts as its address."""
    h = host.strip("[]").lower()
    if h == "localhost" or h.endswith((".localhost", ".local")):
        return True
    try:
        b = ipaddress.IPv6Address(h).packed
    except ValueError:
        v4 = _aton(h)
        return v4 is not None and _private4(v4[0], v4[1])
    if not any(b[:15]) and b[15] <= 1:  # :: and ::1
        return True
    if (b[0] == 0xFE and b[1] & 0xC0 == 0x80) or b[0] & 0xFE == 0xFC:
        return True
    return not any(b[:10]) and b[10] == b[11] == 0xFF and _private4(b[12], b[13])  # ::ffff:a.b.c.d


def _private4(a: int, b: int) -> bool:
    return a in (127, 10, 0) or (a, b) in ((192, 168), (169, 254)) or (a == 172 and 16 <= b <= 31)


def _aton(h: str) -> bytes | None:
    """An IPv4 address the way inet_aton reads it: 1 to 4 parts, hex or octal allowed, the last
    part filling the remaining bytes. Done by hand so the rule gives the same answer on every OS."""
    parts = h.split(".")
    if len(parts) > 4 or not all(p.isascii() and p.isalnum() for p in parts):
        return None
    try:
        nums = [int(p, 16 if p[:2].lower() == "0x" else 8 if p[:1] == "0" and len(p) > 1 else 10)
                for p in parts]  # fmt: skip
    except ValueError:
        return None
    *head, last = nums
    if any(n > 255 for n in head) or last >= 256 ** (5 - len(nums)):
        return None
    return bytes(head) + last.to_bytes(5 - len(nums), "big")
