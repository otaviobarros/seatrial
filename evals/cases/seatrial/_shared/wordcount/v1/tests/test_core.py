import unittest

from wordcount.core import count, words


class CountTest(unittest.TestCase):
    def test_counts_words(self):
        self.assertEqual(count('one two  three'), 3)

    def test_ignores_punctuation(self):
        self.assertEqual(words("Don't stop, now!"), ["don't", 'stop', 'now'])

    def test_empty(self):
        self.assertEqual(count(''), 0)


if __name__ == '__main__':
    unittest.main()
