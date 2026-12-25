"""
Matches a typed question to a list of known phrasings.

Words are normalised (synonyms, plural and verb endings, small typos) and compared with TF-IDF cosine similarity.
A word that no phrasing contains still counts in the length of the question, so "stock price of Apple" does not
match a question about stock just because one word fits. The same question always gives the same scores.
"""

from __future__ import annotations

import math
import re
from collections import Counter

# Words that say nothing about the topic
STOPWORDS = frozenset("""
a about against all always am an and any anything are as at be been being big by can could currently did do does down
each ever for from get give go going had has have here how i ideas if in into is it item items its just know left let
list look many may me much my now of often on one or our please product products put really right see should show so
some soon still tell than that the their them there these they thing things this those to today u up us usually very
was we week were what whats when where which who whose why will with would you your
""".split())

SYNONYMS = {
    "order": "reorder reorders replenish replenishment restock restocking purchase purchases purchasing purchased buy buying "
             "procure procurement po quantity",
    "stock": "inventory warehouse",
    "excess": "surplus overstock overstocked overstocking plenty spare",
    "late": "slowly slow slower slowest longest delayed delay",
    "arrive": "arrival deliver delivered delivery deliveries ship shipped shipping arriving",
    "vendor": "supplier suppliers vendors",
    "forecast": "predict predicted prediction predictions projection projected anticipate anticipated expect expected demand outlook",
    "sell": "sold selling sale sales",
    "churn": "leave leaving quit lose losing lost retention retain slipping",
    "customer": "client clients account accounts store stores buyer buyers",
    "segment": "breakdown group groups grouped cluster clusters kind kinds type types",
    "offer": "pitch suggest suggestion suggestions recommend recommended recommendation recommendations recommender upsell",
    "spend": "budget cost costs spending pay bill",
    "value": "worth dollar dollars money cash usd valuation capital",
    "validation": "validate validated valid clean quality",
    "accuracy": "sure accurate reliable trust precise error errors wape off wrong range ranges precision",
    "health": "healthy degrade degrading degraded",
    "version": "versions deployed deployment",
    "train": "trained training retrained",
    "undecided": "pending waiting wait",
    "defer": "deferred postpone postponed",
    "approve": "approved approval",
    "reject": "rejected",
    "available": "unavailable short shortage shortages",
    "issue": "issues problem problems",
    "warning": "warnings attention",
    "risk": "risky danger",
    "fresh": "recent",
    "urgent": "critical first priority top",
}
GENERIC_WEIGHT = 0.5
UNSEEN_WEIGHT = 1.4           # an unknown word is a sign of another topic
# Too general to identify a topic: a match on these words alone is not a match
GENERIC = frozenset("time month next last day named count value spend model number total good high level units need best more most "
                    "result run take stop issue data".split())
_CANONICAL = {word: key for key, words in SYNONYMS.items() for word in words.split()} | {key: key for key in SYNONYMS}


def _stem(word: str) -> str:
    for ending in ("ing", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 4 and not word.endswith("ss"):
            return word[:-len(ending)]
    return word


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z]+", text.lower().replace("'", ""))
    return [_CANONICAL.get(w) or _CANONICAL.get(_stem(w)) or _stem(w) for w in found if w not in STOPWORDS]


def _one_typo(a: str, b: str) -> bool:
    """One letter added, missing, wrong, or two neighbours swapped."""
    if abs(len(a) - len(b)) > 1:
        return False
    start = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    rest_a, rest_b = a[start:], b[start:]
    return (rest_a[1:] == rest_b[1:] or rest_a[1:] == rest_b or rest_a == rest_b[1:]
            or (rest_a[1::-1] == rest_b[:2] and rest_a[2:] == rest_b[2:]))


class Matcher:
    """Scores a question from 0 to 1 against each key's phrasings; the best phrasing counts."""

    def __init__(self, phrasings: dict[str, tuple[str, ...]]):
        documents = [(key, Counter(words(p))) for key, group in phrasings.items() for p in group]
        # Rare means used by few keys: words that belong to one topic decide between topics
        seen = Counter(w for _, w in {(key, w) for key, counts in documents for w in counts})
        self.idf = {w: (math.log((1 + len(phrasings)) / (1 + n)) + 1) * (GENERIC_WEIGHT if w in GENERIC or w == "customer" else 1)
                    for w, n in seen.items()}
        self.unseen = UNSEEN_WEIGHT * (math.log(1 + len(phrasings)) + 1)
        self.known = sorted(set(self.idf) | set(_CANONICAL) | STOPWORDS)
        self.phrasings = [(key, self._vector(counts)) for key, counts in documents]

    def _vector(self, counts: Counter) -> dict[str, float]:
        weights = {w: n * self.idf.get(w, self.unseen) for w, n in counts.items()}
        length = math.sqrt(sum(v * v for v in weights.values())) or 1.0
        return {w: v / length for w, v in weights.items()}

    def _correct(self, word: str) -> str:
        """The known word that is one typo away. Short words are left alone: too many look alike."""
        if word in self.idf or word in _CANONICAL or len(word) < 5:
            return word
        meant = next((k for k in self.known if k[0] == word[0] and _one_typo(word, k)), word)
        return "" if meant in STOPWORDS else _CANONICAL.get(meant, meant)

    def scores(self, question: str) -> dict[str, float]:
        asked = self._vector(Counter(filter(None, (self._correct(w) for w in words(question)))))
        best: dict[str, float] = {}
        for key, phrase in self.phrasings:
            shared = asked.keys() & phrase.keys()
            score = sum(asked[w] * phrase[w] for w in shared) if shared - GENERIC else 0.0
            best[key] = max(best.get(key, 0.0), score)
        return best
