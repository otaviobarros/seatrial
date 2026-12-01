"""Print the ten most common words in a text file."""
import collections
import re
import sys


def count(text):
    return collections.Counter(re.findall(r"[A-Za-z']+", text))


def main(argv):
    with open(argv[1]) as handle:
        words = count(handle.read())
    for word, n in words.most_common(10):
        print(n, word)


if __name__ == '__main__':
    main(sys.argv)
