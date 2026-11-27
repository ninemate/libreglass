#!/usr/bin/env python3
"""Write the PoC initramfs as an uncompressed "newc" CPIO archive.

The entries are generated here instead of being read from a staging directory,
so the output does not depend on the building user, umask or filesystem, and
no root privileges are needed. Every entry is owned by root:root.
"""

import argparse
import stat


def entry(ino, name, mode, mtime, data=b""):
    encoded = name.encode() + b"\0"
    fields = (
        ino,
        mode,
        0,  # uid
        0,  # gid
        2 if stat.S_ISDIR(mode) else 1,  # nlink
        mtime,
        len(data),
        0, 0,  # device major, minor
        0, 0,  # rdev major, minor
        len(encoded),
        0,  # checksum, unused in newc
    )
    header = b"070701" + b"".join(b"%08X" % field for field in fields)
    return pad(header + encoded) + pad(data)


def pad(block):
    return block + b"\0" * (-len(block) % 4)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--init", required=True, help="binary to pack as /init")
    parser.add_argument("--mtime", required=True, type=int,
                        help="modification time of all entries (Unix seconds)")
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()
    if not 0 <= args.mtime <= 0xFFFFFFFF:
        parser.error("--mtime does not fit the newc format")

    with open(args.init, "rb") as source:
        init = source.read()

    # Keep sorted by name.
    entries = [
        ("dev", stat.S_IFDIR | 0o755, b""),
        ("init", stat.S_IFREG | 0o755, init),
    ]
    archive = b"".join(
        entry(ino, name, mode, args.mtime, data)
        for ino, (name, mode, data) in enumerate(entries, start=1)
    )
    archive += entry(0, "TRAILER!!!", 0, 0)
    archive += b"\0" * (-len(archive) % 512)

    with open(args.output, "wb") as output:
        output.write(archive)


if __name__ == "__main__":
    main()
