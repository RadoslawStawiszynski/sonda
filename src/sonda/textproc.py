"""Text normalization for Polish (and English) used by both indexing and querying.

Pipeline for one token::

    lowercase -> lemma (simplemma: Polish, then English) -> diacritics folding
              -> strip one trailing vowel (light stemming; also unifies leftovers
                 the dictionary does not know)

The same function is applied to documents and queries, so the exact form of a key
does not matter, only that inflected forms collapse onto the same key.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from functools import lru_cache

import simplemma

TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_VOWELS = "aeiouyąę"
_EXTRA_FOLD = str.maketrans({"ł": "l", "Ł": "l", "ø": "o", "đ": "d", "ß": "ss"})


def fold(text: str) -> str:
    """Lowercase and strip diacritics ("Zażółć gęślą" -> "zazolc gesla")."""
    text = text.lower().translate(_EXTRA_FOLD)
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@lru_cache(maxsize=200_000)
def _lemma(word: str) -> str:
    lemma = simplemma.lemmatize(word, lang="pl")
    if lemma == word:
        lemma = simplemma.lemmatize(word, lang="en")
    return lemma.lower()


@lru_cache(maxsize=200_000)
def stem(word: str) -> str:
    """Index/query key for a single word."""
    if word.isdigit():
        return word
    key = fold(_lemma(word.lower()))
    if len(key) >= 4 and key[-1] in _VOWELS:
        key = key[:-1]
    return key


def tokenize(text: str) -> list[tuple[int, int, str]]:
    """Return (start, end, raw_word) for each word token."""
    return [(m.start(), m.end(), m.group()) for m in TOKEN_RE.finditer(text)]


def normalize_text(text: str) -> str:
    """Whole text as a space-separated sequence of stem keys (what FTS5 indexes)."""
    return " ".join(stem(m.group()) for m in TOKEN_RE.finditer(text))


STOPWORDS_PL = frozenset(
    "a aby ale am bardzo bez bo być był była było byli były będzie będą co czy dla do gdy gdzie "
    "go i ich ja jak jako jednak jego jej jest są jeszcze już ji jeśli każdy kiedy która które "
    "który którzy lub ma mają mi mnie mogą może można mój my na nad nam nas nasz nawet nie "
    "niego niej nim od on ona one oni ono oraz po pod przed przez przy się sobie ta tak także "
    "tam te ten to tego tej tu tych tylko u w we wiele więc wszystko właśnie z za ze że żeby "
    "też mu ci tym tę temu którego której którym którą swój swoje ".split()
)
STOPWORDS_EN = frozenset(
    "a about all also an and any are as at be been but by can for from had has have he her his "
    "i if in into is it its more most not of on one or other our out over she so some such than "
    "that the their them then there these they this to up us was we were what when which who "
    "will with would you your ".split()
)
STOPWORDS = STOPWORDS_PL | STOPWORDS_EN


def word_frequencies(text: str, min_len: int = 3) -> Counter[str]:
    """Count words by stem key, skipping stopwords, short tokens and numbers."""
    counts: Counter[str] = Counter()
    for _, _, raw in tokenize(text):
        low = raw.lower()
        if len(low) < min_len or low in STOPWORDS or low.isdigit():
            continue
        counts[low] += 1
    return counts


def top_words(texts: list[str], limit: int = 20) -> list[tuple[str, int]]:
    """Top words across texts; inflected forms are merged, the commonest form is shown."""
    forms: dict[str, Counter[str]] = {}
    for text in texts:
        for word, n in word_frequencies(text).items():
            forms.setdefault(stem(word), Counter())[word] += n
    ranked = sorted(
        ((f.most_common(1)[0][0], sum(f.values())) for f in forms.values()),
        key=lambda x: (-x[1], x[0]),
    )
    return ranked[:limit]
