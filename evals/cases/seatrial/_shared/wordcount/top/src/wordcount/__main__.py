"""Command line: python3 -m wordcount [--top N] [FILE...]"""
import argparse
import sys

from wordcount.core import count, top


def main(argv=None):
    parser = argparse.ArgumentParser(prog='wordcount', description='Count the words in text files.')
    parser.add_argument('files', nargs='*', help='files to read; standard input when none')
    parser.add_argument('--top', type=int, metavar='N', help='print the N most common words instead')
    args = parser.parse_args(argv)
    texts = [open(f, encoding='utf-8').read() for f in args.files] or [sys.stdin.read()]
    if args.top:
        for word, seen in top(' '.join(texts), args.top):
            print(f'{seen}\t{word}')
        return 0
    print(sum(count(t) for t in texts))
    return 0


if __name__ == '__main__':
    sys.exit(main())
