"""Split text into words and count them."""
import re

WORD = re.compile(r"[A-Za-z0-9']+")


def words(text):
    """The words of text, in order, lowercased."""
    return [w.lower() for w in WORD.findall(text)]


def count(text):
    """How many words text holds."""
    return len(words(text))
