#!/usr/bin/env python3
"""Strictly parse an uncompressed "newc" CPIO archive.

Prints one "mode uid gid name" line per entry (complete names, in archive
order) and writes the contents of the entry named by --extract-name to
--extract-to. Fails unless the archive ends with its first TRAILER!!! followed
only by zero padding: the Linux initramfs loader accepts concatenated archives,
which tools that stop at the first trailer would not see.
"""

import argparse
import stat
import sys


def pad4(n):
    return n + (-n % 4)


def parse(data):
    pos, entries = 0, []
    while True:
        header = data[pos:pos + 110]
        if len(header) < 110 or header[:6] != b"070701":
            raise ValueError("bad newc header at offset %d" % pos)
        f = [int(header[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        mode, uid, gid, size, namesize = f[1], f[2], f[3], f[6], f[11]
        name_end = pos + 110 + namesize
        raw = data[pos + 110:name_end]
        if namesize < 1 or raw[-1:] != b"\0":
            raise ValueError("unterminated name at offset %d" % pos)
        name = raw[:-1].decode("utf-8", "strict")
        start = pos + pad4(110 + namesize)
        content = data[start:start + size]
        if len(content) != size:
            raise ValueError("truncated entry %r" % name)
        pos = start + pad4(size)
        if name == "TRAILER!!!":
            return entries, data[pos:]
        entries.append((name, mode, uid, gid, content))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("archive")
    p.add_argument("--extract-name")
    p.add_argument("--extract-to")
    args = p.parse_args()
    try:
        with open(args.archive, "rb") as fh:
            entries, rest = parse(fh.read())
        if rest.strip(b"\0"):
            raise ValueError("data after the first TRAILER!!! (concatenated archive?)")
    except (ValueError, UnicodeDecodeError) as err:
        print("read-cpio: %s" % err, file=sys.stderr)
        return 1
    for name, mode, uid, gid, _ in entries:
        print(stat.filemode(mode), uid, gid, name)
    if args.extract_name:
        matches = [e[4] for e in entries if e[0] == args.extract_name]
        if len(matches) != 1:
            print("read-cpio: %r found %d times" % (args.extract_name, len(matches)),
                  file=sys.stderr)
            return 1
        with open(args.extract_to, "wb") as out:
            out.write(matches[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
