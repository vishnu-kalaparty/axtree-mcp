"""Rates a control's texts: routine, ask first, or refuse. Every text is normalized first, so
look-alike letters, accents and invisible characters cannot hide a word."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

MONEY_REFUSAL = "Payments and trades stay with the user."
PASSWORD_REFUSAL = "this is a password field, and the user types it"

# Cyrillic and Greek letters that look Latin, and curly quotes: code point, then the plain letter.
_FOLD = {
    int(code, 16): plain
    for code, plain in (
        pair.split(":")
        for pair in (
            "0430:a 0435:e 043e:o 0440:p 0441:c 0445:x 0443:y 0456:i 0455:s 0458:j 0501:d "
            "043a:k 043d:h 043c:m 0442:t 0432:b 04bb:h 03bf:o 03b1:a 03b5:e 03c1:p 03bd:v "
            "03c4:t 03b9:i 03ba:k 2019:' 2018:' 02bc:' 0060:' 0131:i"
        ).split()
    )
}


# Letters that draw nothing but are not format characters: Hangul fillers and a blank braille cell.
_BLANK = frozenset("\u3164\u115f\u1160\uffa0\u2800")


def normalize(label: str) -> str:
    """Case folded, decomposed (NFKD) with every accent and invisible character dropped, and
    look-alike letters made Latin: "Sénd" and "Ѕend" both read "send"."""
    s = unicodedata.normalize("NFKD", label.casefold())
    s = "".join(c for c in s if unicodedata.category(c) not in ("Cf", "Mn") and c not in _BLANK)
    return " ".join(s.translate(_FOLD).split())


# Words that send, submit, install or delete, with a few other languages. Whole words only.
_FINAL = (
    "send submit apply order place confirm delete remove post publish reply book authorize "
    "authorise allow approve accept agree subscribe donate install connect finish erase sign "
    "upload invite unsubscribe uninstall deactivate discard overwrite reset revoke merge deploy "
    "forward trash tweet upgrade renew redeem wipe grant run execute "
    "enviar senden envoyer löschen eliminar supprimer "
    "borrar elimina excluir apagar usuń удалить отправить invia wyślij"
).split() + [
    "clear all", "cancel subscription", "cancel plan", "close account", "create account",
    "add card",
] + [
    "empty trash", "move to trash", "don't save", "log out", "shut down", "restart", "force quit",
]  # fmt: skip
# Scripts with no spaces between words: matched anywhere in the label.
_FINAL_CJK = ("送信", "发送", "提交", "删除", "削除", "삭제", "보내기")

# Money and trades. A bare "payment" is refused only as the whole label, not "Payment history".
_MONEY = (
    "pay buy purchase checkout transfer trade sell withdraw payer pagar bezahlen comprar kaufen "
    "acheter vender verkaufen vendre transferir überweisen "
    "оплатить купить paga acquista bestellen zahlen commander zapłać kup"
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
_MONEY_CJK = ("付款", "支付", "购买", "出售", "購入", "支払い", "결제", "구매", "支払う", "注文")

# A control with one of these as its whole label dismisses: a dialog around it does not matter.
SAFE_LABELS = frozenset(
    normalize(x)
    for x in ("cancel", "close", "back", "no", "not now", "later", "dismiss", "don't allow")
)


def _words(words: Iterable[str]) -> re.Pattern[str]:
    alt = "|".join(sorted((re.escape(normalize(w)) for w in words), key=len, reverse=True))
    return re.compile(rf"(?<![^\W_])({alt})(?![^\W_])")  # not inside a longer word


_FINAL_RE, _MONEY_RE = _words(_FINAL), _words(_MONEY)
_FINAL_CJK, _MONEY_CJK = tuple(map(normalize, _FINAL_CJK)), tuple(map(normalize, _MONEY_CJK))
# inside words too (iMessage, Messages); "post" only as a word, so "Postal code" is not one
_COMPOSER = re.compile("message|reply|comment|chat|send|tweet|(?<![^\\W_])post(?![^\\W_])")
_SEARCH = _words("search find filter".split())
_SENSITIVE = _words(
    [
        "card number", "cvv", "cvc", "security code", "expiry", "ssn", "social security",
        "passport", "iban", "routing number", "account number", "pin", "one-time code",
        "verification code", "otp",
    ]
)  # fmt: skip


@dataclass(frozen=True)
class Routine:
    pass


@dataclass(frozen=True)
class Ask:
    reason: str


@dataclass(frozen=True)
class Refuse:
    reason: str


Verdict = Routine | Ask | Refuse


def _hit(s: str, cjk: tuple[str, ...], pattern: re.Pattern[str]) -> str | None:
    m = pattern.search(s)
    return next((w for w in cjk if w in s), None) or (m[1] if m else None)


_PRICE = re.compile(
    r"^[^\w$€£¥₹]*(?:[$€£¥₹]\s?\d[\d.,]*|(?:usd|eur|gbp|jpy|inr|cad|aud|chf|cny)\s?\d[\d.,]*"
    r"|\d[\d.,]*\s?(?:[$€£¥₹]|usd|eur|gbp|jpy|inr|cad|aud|chf|cny))\s*$"
)


def _rate(s: str, who: str, whole_money: bool) -> Verdict:
    """`whole_money`: the words that only count as the whole label (payment, a price)."""
    money = s if whole_money and (s in ("payment", "payments") or _PRICE.match(s)) else None
    if word := money or _hit(s, _MONEY_CJK, _MONEY_RE):
        return Refuse(f'{who} says "{word}". {MONEY_REFUSAL}')
    if word := s if whole_money and s == "get" else _hit(s, _FINAL_CJK, _FINAL_RE):
        return Ask(f'{who} says "{word}"')
    return Routine()


def rate(label: str) -> Verdict:
    s = normalize(label)
    return Routine() if s in SAFE_LABELS else _rate(s, "the label", True)


def rate_context(text: str) -> Verdict:
    """The words of the dialog around a control."""
    return _rate(normalize(text), "the dialog", False)


def worst(verdicts: Iterable[Verdict]) -> Verdict:
    """Any refusal is a refusal; else any ask is an ask."""
    found = list(verdicts)
    return (
        next((v for v in found if isinstance(v, Refuse)), None)
        or next((v for v in found if isinstance(v, Ask)), None)
        or Routine()
    )


def rate_texts(texts: Iterable[str]) -> Verdict:
    """Every text a control exposes: its name, tooltip, inner text. The worst one counts."""
    return worst(rate(t) for t in texts if t)


def is_composer(texts: Iterable[str]) -> bool:
    """A message box: a text that says message, reply, comment, chat, post, send or tweet."""
    return any(_COMPOSER.search(normalize(t)) for t in texts)


def is_sensitive(texts: Iterable[str]) -> bool:
    """A field that asks for a card, an identity document, a bank account or a code: the user types
    it, as with a password."""
    return any(_SENSITIVE.search(normalize(t)) for t in texts)


def is_search(texts: Iterable[str]) -> bool:
    return any(_SEARCH.search(normalize(t)) for t in texts)
