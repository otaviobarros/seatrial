"""Split text into words and count them."""
from collections import Counter
import re

WORD = re.compile(r"[A-Za-z0-9']+")


def words(text):
    """The words of text, in order, lowercased."""
    return [w.lower() for w in WORD.findall(text)]


def count(text):
    """How many words text holds."""
    return len(words(text))


def top(text, n):
    """The n most common words of text as (word, count) pairs, most common first; ties in first-seen order."""
    return Counter(words(text)).most_common(n)
