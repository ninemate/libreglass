#!/usr/bin/env python3
"""Negative tests: check-initramfs.sh must reject tampered archives.

Usage: test-check-initramfs.py INIT INITRAMFS INIT_HOST   (READELF as for the check)
"""

import gzip
import importlib.util
import os
import stat
import subprocess
import sys
import tempfile

spec = importlib.util.spec_from_file_location("mk", os.path.join(os.path.dirname(__file__), "mkinitramfs.py"))
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)

init_path, good_path, host = sys.argv[1:4]
good = gzip.decompress(open(good_path, "rb").read()).rstrip(b"\0")
init = open(init_path, "rb").read()
D, F = stat.S_IFDIR | 0o755, stat.S_IFREG | 0o755


def archive(entries):
    out = b"".join(mk.entry(i, n, m, 0, d) for i, (n, m, d) in enumerate(entries, 1))
    return out + mk.entry(0, "TRAILER!!!", 0, 0)


cases = {
    "second archive replaces init": good + archive([("init", F, b"evil")]),
    "second archive adds a file": good + archive([("extra", F, b"x")]),
    "dev renamed to 'old dev'": archive([("old dev", D, b""), ("init", F, init)]),
    "extra entry": archive([("dev", D, b""), ("init", F, init), ("extra", F, b"")]),
    "init not executable": archive([("dev", D, b""), ("init", stat.S_IFREG | 0o644, init)]),
}
failed = False
with tempfile.TemporaryDirectory() as tmp:
    for label, raw in cases.items():
        path = os.path.join(tmp, "bad.cpio.gz")
        with open(path, "wb") as fh:
            fh.write(gzip.compress(raw + b"\0" * (-len(raw) % 512), mtime=0))
        r = subprocess.run(["sh", "scripts/check-initramfs.sh", init_path, path, host],
                           capture_output=True)
        verdict = "rejected" if r.returncode == 1 else "ACCEPTED/BROKEN"
        print("%s: %s" % (verdict, label))
        failed |= r.returncode != 1
sys.exit(1 if failed else 0)
