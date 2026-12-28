#!/usr/bin/env python3
"""Takes every line that mentions a password out of old logs: clean_logs.py <log> [<log> ...]. Until the secure logins the
server wrote weak password sums, and players' words (also in the lines of the NPCs who heard them). Prints counts only,
never a line. The file is rewritten in place, so a program that appends to it (the editor's log) can go on."""
import os, re, sys

WORD = re.compile(rb'passw', re.I)


def clean(path):
    with open(path, 'r+b') as f:
        lines = f.read().splitlines(True)
        keep = [x for x in lines if not WORD.search(x)]
        if len(keep) != len(lines):
            f.seek(0)
            f.write(b''.join(keep))
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
    return len(keep), len(lines) - len(keep)


if __name__ == '__main__':
    for p in sys.argv[1:]:
        if os.path.isfile(p):
            print('   %s: %d lines kept, %d that mention passwords removed' % ((os.path.basename(p),) + clean(p)))
