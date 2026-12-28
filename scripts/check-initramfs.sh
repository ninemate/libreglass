#!/bin/sh
# Usage: check-initramfs.sh INIT INITRAMFS INIT_HOST
# Checks the build outputs. Runs nothing built for the target.
set -eu
export LC_ALL=C TZ=UTC

[ $# -eq 3 ] || { echo "usage: $0 INIT INITRAMFS INIT_HOST" >&2; exit 2; }
init=$1 initramfs=$2 init_host=$3
readelf=${READELF:-aarch64-linux-gnu-readelf}
marker='LG-G1-POC: init reached'

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }

"$readelf" -h "$init" >"$tmp/header"
grep -Eq 'Class: +ELF64' "$tmp/header" || fail "$init is not ELF64"
grep -Eq 'Machine: +AArch64' "$tmp/header" || fail "$init is not AArch64"
grep -Eq 'Type: +EXEC' "$tmp/header" || fail "$init is not an executable (ET_EXEC)"
ok "init is an AArch64 ELF64 executable"

"$readelf" -l "$init" >"$tmp/segments"
"$readelf" -d "$init" >"$tmp/dynamic"
! grep -Eq 'INTERP|DYNAMIC' "$tmp/segments" || fail "$init has an interpreter or dynamic segment"
! grep -q 'NEEDED' "$tmp/dynamic" || fail "$init needs shared libraries"
ok "init is statically linked"

gzip -dc "$initramfs" >"$tmp/archive.cpio" || fail "$initramfs is not valid gzip"
[ "$(head -c 6 "$tmp/archive.cpio")" = 070701 ] || fail "archive is not in newc format"

# One "mode uid gid name" line per entry, with complete names. The parser
# rejects anything after the first trailer but zero padding.
python3 -I scripts/read-cpio.py "$tmp/archive.cpio" --extract-name init \
    --extract-to "$tmp/init" >"$tmp/actual" || fail "archive is malformed"
cat >"$tmp/expected" <<'LIST'
drwxr-xr-x 0 0 dev
-rwxr-xr-x 0 0 init
LIST
diff -u "$tmp/expected" "$tmp/actual" >&2 || fail "unexpected archive entries"
ok "archive holds exactly dev/ and an executable init, owned by root"

cmp -s "$init" "$tmp/init" || fail "init in the archive differs from $init"
ok "init in the archive matches the built binary"

# The host build is a child of this script, never PID 1: it prints and exits.
case $init_host in */*) ;; *) init_host=./$init_host ;; esac
status=0
timeout 10 "$init_host" >"$tmp/output" || status=$?
[ "$status" -eq 0 ] || fail "host init exited with status $status"
printf '%s\n' "$marker" | cmp -s - "$tmp/output" || fail "host init did not print '$marker'"
ok "host init printed '$marker' and exited 0"
