# Builds the PoC init and its initramfs. See docs/poc/README.md.

CROSS_COMPILE ?= aarch64-linux-gnu-
HOSTCC ?= cc
PYTHON ?= python3
BUILD := build

# Timestamp of every archive entry: the last commit's, or 0 outside a git checkout.
SOURCE_DATE_EPOCH ?= $(or $(shell git log -1 --format=%ct 2>/dev/null),0)

CFLAGS_INIT := -O2 -Wall -Wextra

SRC := poc/init/poc-init.c
INIT := $(BUILD)/init
INIT_HOST := $(BUILD)/init-host
INITRAMFS := $(BUILD)/poc-initramfs.cpio.gz

.PHONY: all initramfs host check test-check clean FORCE
.DELETE_ON_ERROR:

all: initramfs

initramfs: $(INITRAMFS)

host: $(INIT_HOST)

$(BUILD):
	mkdir -p $@

# Rewritten only when the compilers change, so that switching one rebuilds.
$(BUILD)/toolchain: FORCE | $(BUILD)
	@echo '$(CROSS_COMPILE)gcc $(HOSTCC) $(CFLAGS_INIT)' | cmp -s - $@ || \
		echo '$(CROSS_COMPILE)gcc $(HOSTCC) $(CFLAGS_INIT)' > $@

$(INIT): $(SRC) $(BUILD)/toolchain
	$(CROSS_COMPILE)gcc $(CFLAGS_INIT) -static -s -o $@ $<

$(INIT_HOST): $(SRC) $(BUILD)/toolchain
	$(HOSTCC) $(CFLAGS_INIT) -o $@ $<

# Always repacked: SOURCE_DATE_EPOCH may differ from the previous run.
$(INITRAMFS): $(INIT) scripts/mkinitramfs.py FORCE
	$(PYTHON) scripts/mkinitramfs.py --mtime '$(SOURCE_DATE_EPOCH)' --init $(INIT) -o $(BUILD)/poc-initramfs.cpio
	gzip -n -9 -f $(BUILD)/poc-initramfs.cpio

check: $(INITRAMFS) $(INIT_HOST)
	READELF='$(CROSS_COMPILE)readelf' sh scripts/check-initramfs.sh $(INIT) $(INITRAMFS) $(INIT_HOST)

# Tampered archives must fail the check.
test-check: check
	READELF='$(CROSS_COMPILE)readelf' $(PYTHON) scripts/test-check-initramfs.py $(INIT) $(INITRAMFS) $(INIT_HOST)

clean:
	rm -rf $(BUILD)
