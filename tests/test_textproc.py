import pytest

from sonda.textproc import fold, normalize_text, stem, top_words, word_frequencies


def test_fold_diacritics() -> None:
    assert fold("Zażółć gęślą jaźń") == "zazolc gesla jazn"
    assert fold("ŁÓDŹ") == "lodz"


@pytest.mark.parametrize(
    "forms",
    [
        ["wyszukiwarka", "wyszukiwarki", "wyszukiwarce", "wyszukiwarkę", "wyszukiwarek"],
        ["książka", "książki", "książce", "książek"],
        ["szukać", "szukamy", "szukania"],
        ["kot", "koty", "kotów"],
        ["engine", "engines"],
    ],
)
def test_inflected_forms_share_a_key(forms: list[str]) -> None:
    assert len({stem(f) for f in forms}) == 1, [stem(f) for f in forms]


def test_diacritics_do_not_change_key() -> None:
    assert stem("żółć") == stem("zolc")
    assert stem("Kraków") == stem("krakow")


def test_unrelated_words_stay_apart() -> None:
    assert stem("dom") != stem("pies")
    assert stem("chleb") != stem("kolej")


def test_digits_untouched() -> None:
    assert stem("1364") == "1364"


def test_normalize_text_keeps_order() -> None:
    assert normalize_text("Pies i kot, koty!").split()[-2:] == [stem("kot"), stem("koty")]


def test_word_frequencies_skip_stopwords() -> None:
    c = word_frequencies("To jest the dom i dom oraz 123 on")
    assert c == {"dom": 2}


def test_top_words_merges_inflections() -> None:
    words = dict(top_words(["wyszukiwarka wyszukiwarki wyszukiwarce", "kolej"], 5))
    assert words and max(words.values()) == 3
