import pytest

from axtree_mcp.core.safety import MONEY_REFUSAL, Ask, Refuse, Routine, normalize, rate
from support import read_csv

KINDS = {"ask": Ask, "refuse": Refuse, "routine": Routine}


@pytest.mark.parametrize(("label", "answer"), read_csv("labels.csv"))
def test_label_gets_its_answer(label: str, answer: str):
    assert isinstance(rate(label), KINDS[answer])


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
