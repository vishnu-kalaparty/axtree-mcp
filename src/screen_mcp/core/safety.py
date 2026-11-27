"""Rates a control's label: routine, ask first, or refuse. The label is normalized first, so
look-alike letters and invisible characters cannot hide a word."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

MONEY_REFUSAL = "Payments and trades stay with the user."

# Words that send, submit, install or delete, with a few other languages. Whole words only.
_FINAL = (
    "send submit apply order place confirm delete remove post publish reply book authorize "
    "authorise allow approve accept agree subscribe donate install connect finish erase sign "
    "enviar senden envoyer löschen eliminar supprimer"
).split() + ["empty trash", "move to trash", "don't save"]
# Scripts with no spaces between words: matched anywhere in the label.
_FINAL_CJK = ("送信", "发送", "提交")

# Money and trades. A bare "payment" is refused only as the whole label, not "Payment history".
_MONEY = (
    "pay buy purchase checkout transfer trade sell withdraw payer pagar bezahlen comprar kaufen "
    "acheter vender verkaufen vendre transferir überweisen"
).split() + [
    "pay now",
    "buy now",
    "check out",
    "place order",
    "complete order",
    "send money",
    "place your order",
    "make payment",
    "submit payment",
]
_MONEY_CJK = ("付款", "支付", "购买", "出售", "購入", "支払い", "결제", "구매")

# Cyrillic and Greek letters that look Latin, and curly quotes: code point, then the plain letter.
_FOLD = {
    int(code, 16): plain
    for code, plain in (
        pair.split(":")
        for pair in (
            "0430:a 0435:e 043e:o 0440:p 0441:c 0445:x 0443:y 0456:i 0455:s 0458:j 0501:d "
            "043a:k 043d:h 043c:m 0442:t 0432:b 04bb:h 03bf:o 03b1:a 03b5:e 03c1:p 03bd:v "
            "03c4:t 03b9:i 03ba:k 2019:' 2018:' 02bc:' 0060:'"
        ).split()
    )
}


def _words(words: Iterable[str]) -> re.Pattern[str]:
    alt = "|".join(sorted(map(re.escape, words), key=len, reverse=True))
    return re.compile(rf"(?<![^\W_])({alt})(?![^\W_])")  # not inside a longer word


_FINAL_RE, _MONEY_RE = _words(_FINAL), _words(_MONEY)


@dataclass(frozen=True)
class Routine:
    pass


@dataclass(frozen=True)
class Ask:
    reason: str


@dataclass(frozen=True)
class Refuse:
    reason: str


def normalize(label: str) -> str:
    """NFKC, no format or combining characters, case folded, look-alikes made Latin."""
    s = unicodedata.normalize("NFKC", label)
    s = "".join(c for c in s if unicodedata.category(c) not in ("Cf", "Mn"))
    return " ".join(s.casefold().translate(_FOLD).split())


def _hit(s: str, cjk: tuple[str, ...], pattern: re.Pattern[str]) -> str | None:
    m = pattern.search(s)
    return next((w for w in cjk if w in s), None) or (m[1] if m else None)


def rate(label: str) -> Routine | Ask | Refuse:
    s = normalize(label)
    if word := s if s in ("payment", "payments") else _hit(s, _MONEY_CJK, _MONEY_RE):
        return Refuse(f'the label says "{word}". {MONEY_REFUSAL}')
    if word := _hit(s, _FINAL_CJK, _FINAL_RE):
        return Ask(f'the label says "{word}"')
    return Routine()
