import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from wordcount.__main__ import main
from wordcount.core import top


class TopTest(unittest.TestCase):
    def test_most_common_first(self):
        self.assertEqual(top('b a b c b a', 2), [('b', 3), ('a', 2)])

    def test_ties_keep_first_seen_order(self):
        self.assertEqual(top('x y z', 2), [('x', 1), ('y', 1)])

    def test_flag_prints_counts_and_words(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'notes.txt'
            path.write_text('Tea and tea and cake')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(['--top', '2', str(path)]), 0)
        self.assertEqual(out.getvalue(), '2\ttea\n2\tand\n')


if __name__ == '__main__':
    unittest.main()
