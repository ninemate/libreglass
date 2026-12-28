# PoC init and initramfs

[`poc/init/poc-init.c`](../../poc/init/poc-init.c) is the proof-of-concept `/init`.
The build links it statically for AArch64 and packs it into a gzip-compressed
"newc" CPIO initramfs.

> **Warning:** the built image has never been run on a TV. Do not boot it on one
> without the owner: a live test has to be agreed beforehand and done with the
> owner present, who can reach the TV's power
> ([handover](../handover.md), milestone 3, in Hungarian).

## Requirements

- GNU make, Python 3, gzip
- an AArch64 Linux GCC cross toolchain with a static C library
- for `make check`: a host C compiler on Linux and the toolchain's
  `readelf`

On Debian or Ubuntu:

```sh
sudo apt-get install make python3 gcc libc6-dev gcc-aarch64-linux-gnu libc6-dev-arm64-cross
```

Root is needed only to install packages, not to build.

## Build and check

```sh
make          # build/poc-initramfs.cpio.gz
make check    # build, then verify the outputs
make test-check  # also check that tampered archives are rejected
make clean    # remove build/
```

The compiler is `${CROSS_COMPILE}gcc`, with `CROSS_COMPILE` defaulting to
`aarch64-linux-gnu-`. To use another toolchain, such as the Arm GNU 8.2-2019.01
one named in the handover:

```sh
make check CROSS_COMPILE=/path/to/gcc-arm-8.2-2019.01-x86_64-aarch64-linux-gnu/bin/aarch64-linux-gnu-
```

`HOSTCC` (default `cc`) builds the host copy of the init.

`make check` verifies that:

- `build/init` is a statically linked AArch64 ELF executable;
- the archive holds exactly `dev/` and an executable `init`, both owned by root,
  and that `init` is the built binary;
- the host build, run as an ordinary process (not PID 1), prints
  `LG-G1-POC: init reached` and exits 0.

The check does not run the AArch64 binary, and nothing here exercises the PID 1
path (devtmpfs, console, UDP broadcast).

## Reproducibility

Entries are written in a fixed order, owned by root:root, and gzip stores no
name or timestamp. Every entry's modification time is `SOURCE_DATE_EPOCH`, which
defaults to the time of the last commit (0 outside a git checkout):

```sh
make SOURCE_DATE_EPOCH=0
```

The same source, `SOURCE_DATE_EPOCH`, toolchain (compiler, binutils and C
library) and gzip give a byte-identical image. A different toolchain gives a
different binary, so the output is not expected to match the SHA-256 of the
hand-made archive recorded in the handover.

## CI

The [workflow](../../.github/workflows/initramfs.yml) runs the build and the check
on every push and pull request with Ubuntu's cross compiler, and uploads the
image as the `poc-initramfs` artifact. The warning above applies to it too.
