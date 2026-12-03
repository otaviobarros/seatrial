"""Command line: python3 -m wordcount [FILE...]"""
import argparse
import sys

from wordcount.core import count


def main(argv=None):
    parser = argparse.ArgumentParser(prog='wordcount', description='Count the words in text files.')
    parser.add_argument('files', nargs='*', help='files to read; standard input when none')
    args = parser.parse_args(argv)
    texts = [open(f, encoding='utf-8').read() for f in args.files] or [sys.stdin.read()]
    total = sum(count(t) for t in texts)
    print(total)
    return 0


if __name__ == '__main__':
    sys.exit(main())
