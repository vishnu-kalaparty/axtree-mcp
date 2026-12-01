from axtree_mcp.core.safety import (
    MONEY_REFUSAL,
    SAFE_LABELS,
    Ask,
    Refuse,
    Routine,
    is_composer,
    is_search,
    is_sensitive,
    normalize,
    rate,
    rate_context,
    rate_texts,
)
from support import every, read_csv

KINDS = {"ask": Ask, "refuse": Refuse, "routine": Routine}


def _label_gets_its_answer(label: str, answer: str):
    assert isinstance(rate(label), KINDS[answer])


def test_label_gets_its_answer():
    every(("label", "answer"), read_csv("labels.csv"), _label_gets_its_answer)


def test_a_label_with_the_word_far_to_the_right_still_asks():
    assert isinstance(rate("x" * 70 + " submit"), Ask)


def test_ask_names_the_matched_word():
    assert rate("Send") == Ask('the label says "send"')
    assert rate("Sub\U0000200bmit application") == Ask('the label says "submit"')
    assert rate("\U00000405end") == Ask('the label says "send"')


def test_refusal_names_the_word_and_the_user_keeps_payments():
    r = rate("Buy")
    assert isinstance(r, Refuse) and 'the label says "buy"' in r.reason
    assert MONEY_REFUSAL in r.reason and MONEY_REFUSAL == "Payments and trades stay with the user."


def test_money_is_checked_before_final_words():
    assert isinstance(rate("Send money"), Refuse)
    assert isinstance(rate("Place order"), Refuse)


def test_a_bare_payment_label_is_refused_but_payment_history_is_not():
    assert rate("Payment") == Refuse(f'the label says "payment". {MONEY_REFUSAL}')
    assert rate("Payment history") == Routine()


def test_normalize_folds_what_hides_a_word():
    assert normalize("  Don\U00002019t\U000000a0  Sa\U0000200bve ") == "don't save"
    assert normalize("\U0000ff33\U00000435nd") == "send"
    assert normalize("x\U00000301y") == "xy"


def test_a_word_inside_a_longer_word_does_not_count():
    assert rate("Sendmail") == Routine()
    assert rate("Prepay") == Routine()


def test_any_text_that_refuses_refuses_and_any_that_asks_asks():
    assert isinstance(rate_texts(["Close", "Delete everything"]), Ask)
    assert isinstance(rate_texts(["Next", "Pay now"]), Refuse)
    assert isinstance(rate_texts(["Delete", "Pay now"]), Refuse)  # a refusal beats an ask
    assert rate_texts(["Next", "Back", ""]) == Routine()
    assert rate_texts([]) == Routine()


def test_the_words_of_a_dialog_are_rated_with_their_own_reason():
    assert rate_context("Delete 3 files? This cannot be undone.") == Ask('the dialog says "delete"')
    assert isinstance(rate_context("Pay $5 now?"), Refuse)
    assert rate_context("Save changes before closing?") == Routine()
    assert rate_context("") == Routine()


def test_the_labels_that_dismiss_are_found_after_normalizing():
    for label in (
        "Cancel",
        "CLOSE",
        "Not Now",
        "Don\U00002019t Allow",
        "Dismiss",
        "Later",
        "No",
        "Back",
    ):
        assert normalize(label) in SAFE_LABELS
    assert normalize("OK") not in SAFE_LABELS


def test_composer_and_search_words():
    assert is_composer(["Message"]) and is_composer(["Write a reply"]) and is_composer(["Tweet"])
    assert not is_composer(["Description"]) and not is_composer(["Postal code"])
    assert is_composer(["iMessage"]) and is_composer(["Messages"]) and is_composer(["Chatroom"])
    assert is_search(["Search"]) and is_search(["Find in page"]) and is_search(["Filter items"])
    assert not is_search(["Name"])


def test_accents_and_decomposed_letters_do_not_hide_a_word():
    assert normalize("S\U000000e9nd") == normalize("Se\U00000301nd") == "send"
    assert normalize("\U000000c9rase") == "erase" and normalize("l\U000000f6schen") == "loschen"


def test_a_dotless_i_and_blank_letters_do_not_hide_a_word():
    assert rate("Subm\U00000131t") == Ask('the label says "submit"')
    assert normalize("S\U00003164e\U00002800n\U0000115fd\U00001160") == "send"
    assert normalize("\U0000ffa0send") == "send"


def test_a_price_is_money_and_the_reason_says_what_was_read():
    assert rate("$4.99") == Refuse(f'the label says "$4.99". {MONEY_REFUSAL}')
    assert isinstance(rate("4,99 EUR"), Refuse) and isinstance(rate(" \U000020ac 10 "), Refuse)
    assert rate("Page 4") == Routine() and rate("4.99 stars") == Routine()


def _fields_that_ask_for_these_are_sensitive(label: str):
    assert is_sensitive([label])


def test_fields_that_ask_for_these_are_sensitive():
    every(
        "label",
        [
            "Card number",
            "CVV",
            "cvc",
            "Security Code",
            "Expiry",
            "SSN",
            "Social Security number",
            "Passport",
            "IBAN",
            "Routing number",
            "Account number",
            "PIN",
            "One-time code",
            "Verification code",
            "OTP",
            "Enter your PIN",
        ],
        _fields_that_ask_for_these_are_sensitive,
    )


def _other_fields_are_not(label: str):
    assert not is_sensitive([label])


def test_other_fields_are_not():
    every(
        "label",
        ["Name", "Opinion", "Spinning", "Description", "Pinterest", "Notes"],
        _other_fields_are_not,
    )
