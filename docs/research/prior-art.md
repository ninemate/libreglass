# Prior art: custom kernels on LG webOS TVs via kexec

Status: 2026-12-02. Desk research only. Nothing here was run on a TV.

Our target is the LG OLED G1 (LG1212 / O20N, Cortex-A55, stock kernel `4.4.84-229.kcl4tv.6`, webOS 6.5.3, `CONFIG_KEXEC=y`, `kexec_load_disabled=0`, no `CONFIG_BLK_DEV_INITRD`). See [handover.md](../handover.md) (Hungarian) for the facts this builds on.

**Legend.** **[F]** fact stated in the cited source (we read it, we did not reproduce it). **[I]** our inference. Repositories are cited at the commit we read, so later changes may differ. Identifiers such as MACs, serials and IPs that appear in some of these sources are deliberately left out.

## Summary

| Project | TV / SoC | Stock kernel | Result |
|---|---|---|---|
| [Pokropow/LG-TV-OSS](https://github.com/Pokropow/LG-TV-OSS/tree/fd6a418) | C2 OLED65C21LA, LG1213 "o22", aarch64 | 5.4.268 (webOS 24 firmware) | **Works**: kexec, Alpine from USB, Ethernet, UART, telnet, GPU, audio. Has reboot and display glitches |
| [RodriguezCF/LG-C1-kernel](https://github.com/RodriguezCF/LG-C1-kernel/tree/7057f2e) | C1 OLED65C17LB, O20B0, aarch64 | 4.4.84-229.1.kavir.2 (webOS 6.0) | **Failed**: `kexec -l` ok, `kexec -e` resets after 10–15 s, no output seen |
| [Hubert-Rybak/chiaki-lg-fork](https://github.com/Hubert-Rybak/chiaki-lg-fork/tree/bb759ee#tested-on) | G1 OLED65G13LA, O20N, `lge,lg1212` | **4.4.84-229.kcl4tv.6** (ours) | No kexec. A webOS app, plus a kernel-module build for our exact kernel |
| [ggfuchsi-oss/lg-webos-kexec](https://github.com/ggfuchsi-oss/lg-webos-kexec/tree/65ac573) | 50UP81009LR, Realtek RTD2875, armv7 | 4.4.3 (webOS 6.5) | Partial: own kernel reaches userspace, then a watchdog reset at about 10–21 s |
| [akvkovalev/LG_Linux_TV](https://github.com/akvkovalev/LG_Linux_TV/tree/364f7fd) | 43UN71006LB, Realtek rtd288o, armv7 | 4.4.84 (webOS 5.6.1) | **Works**: own kernel, MICOM keepalive, Ethernet, netconsole, framebuffer, Xorg |

Three things recur across every project that got further than C1:

1. **A watchdog or the MICOM resets the SoC roughly 10–22 s after `kexec -e` unless it is fed.** This was found independently on o22 (C2) and two Realtek boards [F]. The C1's "failed" handover fits the same timing [I].
2. **Secondary CPUs are taken offline in the *old* kernel before `kexec -e`.** `maxcpus=1` only affects the new kernel [F, LG_Linux_TV].
3. **The new kernel still needs the stock per-unit cmdline fields and memory carve-outs**, such as `hma=`, `vmalloc=`, `ethaddr=` and the AVS calibration values, because LG drivers read them from the cmdline [F, C2].

## C2: Pokropow/LG-TV-OSS

Sources: [README](https://github.com/Pokropow/LG-TV-OSS/blob/fd6a418/README.md), [docs/INSTALL.md](https://github.com/Pokropow/LG-TV-OSS/blob/fd6a418/docs/INSTALL.md), [PATCHES.md](https://github.com/Pokropow/LG-TV-OSS/blob/fd6a418/PATCHES.md), [boot_kernel.sh](https://github.com/Pokropow/LG-TV-OSS/blob/fd6a418/boot_kernel.sh).

- **Hardware and kernel [F].** OLED65C21LA, LG1213 "o22", aarch64. The TV runs webOS 24 firmware with stock kernel `5.4.268-320`. This is a different SoC generation and kernel line from our G1 (O20N, 4.4.84), so the ideas carry over but no binaries or patches do [I].
- **Source and build [F].** They used LG's webOS 24 GPL drop (`linux-and-kdriver_okapi-3`, 5.4.268) with `CHIP_NAME` patched from `o24` to `o22`. The first working boot used the webOS 23 drop (5.4.96). The drop contains `linux-rockhopper` plus LG's `kdriver` SoC/display/audio stack, and `build.sh` builds both. Extract it with `tar`, not 7-Zip, which breaks the dt-bindings symlinks.
- **Kernel changes [F]:**
  - `BLK_DEV_INITRD` and `RD_GZIP`.
  - fbcon and fonts.
  - `LG_BUILTIN_KDRIVER=y`, because a module-laden initramfs was too large.
  - Bluetooth and panfrost options.
  - **`micom_pet`**, an `early_initcall` that sends a 3-byte read of command `0xC0` through the ARM→MICOM mailbox every 200 ms. This was reimplemented from `kdriver/chip/o22/ucom`.
  - A `kdrv_skip=` parameter to skip individual kdriver init functions.
- **kexec [F]:**
  - kexec-tools 2.0.32, built static in an aarch64 Alpine container under qemu-user, with the tarball pinned by SHA-256.
  - The load is `kexec --no-checks -l Image --initrd=boot-initramfs.cpio.gz --command-line=…`, with **no `--dtb`**, so kexec-tools reuses the running device tree.
  - The cmdline is about 20 per-unit fields copied from stock `/proc/cmdline` (piped over SSH, never stored on the TV or in the repo), plus `micom_pet=on kdrv_skip=GPU_Init initcall_blacklist=wdt_detect_init loglevel=4 console=ttyAMA0,115200n81 root=LABEL=alpineroot devtmpfs.mount=1` and the stock `vmalloc=`/`hma=` values.
  - The script's order is: `kexec -l` (in a retry loop), then unbind the `wdt-detect` platform driver, `insmod fix_stuck_cpus.ko`, write `0` to `/proc/lg/pm/mp_enable` (LG's CPU hotplug governor), offline CPUs 1–3, and `kexec -e` ([boot_kernel.sh L93–127](https://github.com/Pokropow/LG-TV-OSS/blob/fd6a418/boot_kernel.sh#L93-L127)).
  - `fix_stuck_cpus.ko` is built against the stock kernel and live-patches `cpus_are_stuck_in_kernel()` to always return false. The repo does not say which failure it avoids. Because it is inserted *after* a successful load, it is not a load prerequisite [F]. In upstream arm64 5.4, `machine_kexec()` hits a `BUG_ON` at execute time when that function returns true, which fits the order [I].
- **Initramfs [F].** Static busybox with `/init` as a shell script. It writes `USB` to `/proc/usercalls`, because LG defers USB init with a `user_initcall`. It then finds `LABEL=alpineroot` and runs `switch_root`.
- **Worked [F].** Alpine from USB, UART and telnet shell, Ethernet with DHCP, panfrost GPU, ALSA audio after LG DSP firmware load from the read-only eMMC partitions, Plasma Bigscreen.
- **Failed or limited [F]:**
  - A reboot from their OS is treated by the TV as a crash; they suspect the MICOM is not told about a clean shutdown.
  - The screen sometimes turns a single colour.
  - 4K runs at 15 fps.
  - The audio DSP boot races; recovering needs a reboot.
  - An occasional `udevd` panic at boot.
  - Random SIGSEGV with LG's CPU hotplug governor active.
- **Hard-won lessons [F]:**
  - The MICOM resets the SoC about **22 s** after nobody feeds it. They confirmed this on stock by killing `micomservice`. They call it "the single hardest bug" because it leaves no panic and no dump.
  - **Never use `ignore_loglevel`.** Every printk is clocked out of `ttyAMA0` at 115200 and blocks, even with nothing attached.
- **Return to webOS [F].** Power-cycle. eMMC stays untouched.
- **Risks [F].** The rootfs runs an unauthenticated root telnet on port 23 and adds a fixed fallback IP. A stale binfmt/qemu setup produced random compiler segfaults that looked like a broken build.

## C1: RodriguezCF/LG-C1-kernel

Source: [README](https://github.com/RodriguezCF/LG-C1-kernel/blob/7057f2e/README.md) (the public log includes per-unit cmdline values; we do not repeat them).

- **Hardware and kernel [F].** OLED65C17LB, chip `O20B0`, webOS 6.0, firmware 4.05.48, kernel `4.4.84-229.1.kavir.2`, aarch64. Stock config has `KEXEC=y`, no `CRASH_DUMP`, no `PSTORE`, `ARM_SP805_WATCHDOG=y`, `DPM_WATCHDOG=y`, `MMCOOPS=y` and `PANIC_TIMEOUT=0`.
- **Source [F].** LG "webOS 6.0 ON 1.0" for the C1, archive 2 → `soc/o20n_mt7921.tgz` → `linux-rockhopper_build_o20`. That build is 4.4.84-214 and contains `.config`, `System.map` and headers, but **no implementation `.c` files** for the LG-specific parts (mmcoops, wdt_log, wdt_detect, `machine_kexec.c`). This is the same package family and the same gap our handover found for the G1 [F + handover].
- **kexec [F]:**
  - A dynamic `kexec` run from USB through its own `ld-linux-aarch64.so.1` and libraries.
  - The load was `kexec -l Image --dtb=<dumped running DTB> --initrd=initramfs.cpio.gz --append='console=ttyAMA0,115200n81 earlycon=pl011,mmio32,0xfe000000 ignore_loglevel loglevel=8 rdinit=/init root=/dev/ram0 rw maxcpus=1 nr_cpus=1 reset_devices irqpoll'`.
  - The README does not say which kernel was in `Image`, nor whether CPUs were offlined first.
- **Result [F].**
  - `kexec -l` succeeded (`kexec_loaded=1`).
  - `kexec -e` led to a reset after about 10–15 s, and the TV then booted webOS again.
  - They saw nothing at all: no UART, no framebuffer, no pstore.
  - faultmanager logged `PowerOnReason=cpuAbnormal` (MICOM code `0x2d`).
  - LG's dump partition, found by parsing LG `partinfo` in p2/p3, records a SysRq panic but stays unchanged after `kexec -e`.
  - They concluded the kexec path is "not viable at this stage" and that UART is the next step.
- **Our reading [I].** The evidence does not show that the new kernel never ran. The 10–15 s reset matches the unfed-watchdog resets seen on C2 and the Realtek boards. The cmdline also stacked several handicaps:
  - `ignore_loglevel` with `loglevel=8` (the console stall C2 describes);
  - none of the stock `hma=`/`vmalloc=`/per-unit fields;
  - `root=/dev/ram0`;
  - no LAN signal;
  - no MICOM feeding.

  `cpuAbnormal` is consistent with a MICOM watchdog reset.
- **Risks noted [F].** The bootloader has RSA and "kernel verification failed" strings. Do not flash kernel, rootfs or tvservice partitions.

## G1 (same kernel as ours): Hubert-Rybak/chiaki-lg-fork

Sources: [README §Tested on](https://github.com/Hubert-Rybak/chiaki-lg-fork/blob/bb759ee/README.md#tested-on), [kernel/build-webos-module.sh](https://github.com/Hubert-Rybak/chiaki-lg-fork/blob/bb759ee/kernel/build-webos-module.sh).

- **Hardware and kernel [F].** OLED65G13LA, webOS 6.5.3, firmware 03.53.45, `O20N_DVB_EU`, `lge,lg1212`, `4.4.84-229.kcl4tv.6`. This is byte-for-byte the same version string and firmware as our TV.
- **What it is [F].** A PlayStation Remote Play app that runs under webOS. It has no kexec, but it ships a kernel-module build path.
- **Kernel source [F].** `build-webos-module.sh` downloads LG **webOS 5.0 JO-2.0** for model OLED55GXRLA (archive 2), then extracts `SoC_BSP_webOS_5.0.tar` → `webOS5.0_SIC_Opensource/GPL_2.0/kdriver.tar.gz` → `kdriver/kernel/linux-4.4-lg115x.tgz`, with every layer pinned by SHA-256. It then runs `lg1k_defconfig` with `LG_BUILTIN_KDRIVER`, `MODULES`, `PREEMPT`, no `MODVERSIONS` and no `MODULE_SIG`, builds with `aarch64-linux-gnu-`, and checks `vermagic: 4.4.84 `.
- **Result [F].** Modules built this way loaded on the G1. The author later **withdrew** them: a matching generic `4.4.84` vermagic "does not prove compatibility with LG's firmware-specific vendor kernel ABI". The current release changes `webos-bluetooth-service` memory at runtime (root) instead and restores it on exit.
- **Relevance [I]:**
  - This is the only public, scripted path we found to a 4.4.84 LG tree that contains `.c` files and builds for arm64. Whether it contains working O20N/LG1212 platform code (DTS, `drivers/soc/lg1k`, stmmac glue, ucom) is not established.
  - It also shows the stock G1 kernel accepts out-of-tree modules with generic vermagic. That matters if we ever need a C2-style helper module on the stock side, and so does the author's ABI warning.

## Other public work

- **[ggfuchsi-oss/lg-webos-kexec](https://github.com/ggfuchsi-oss/lg-webos-kexec/tree/65ac573) [F]** ([README](https://github.com/ggfuchsi-oss/lg-webos-kexec/blob/65ac573/README.md)):
  - Hardware and setup: 50UP81009LR, Realtek RTD2875, armv7, webOS 6.5, rooted with the Homebrew Channel. Static kexec built with a musl toolchain, run from the stock `startup.sh`; bootloader, ATF and OP-TEE are never touched.
  - Source and build: LG's **K7LP GPL `linux-4.4.3`** tree from the `03.53.45` K7LP tarball on LG's open-source site (not re-hosted), built with the `.config` captured from the TV, which the repo commits.
  - Before booting anything, it does a "safe PoC": it stages the TV's own kernel with `--dtb=/sys/firmware/fdt` and the stock `/proc/cmdline`, checks `kexec_loaded` 0→1, then unloads (`kexec -u`) and checks 1→0.
  - Its own kernel reaches userspace (shown by user-mode page faults), then a SoC watchdog resets the TV at about 10–21 s.
  - Return to webOS: the reset brings the TV "back to stock"; otherwise pull power. `/tmp` is wiped by every reset.
  - It found that the stock driver's register pokes become no-ops under kexec because of an unmapped virtual address, and rewrote the pet to work from userspace through `/dev/mem`. That fix only passed a 5 s smoke test under stock webOS; the README says it is **not yet proven in a live kexec boot**. It is a proposed fix, not a demonstrated one.
  - The tiled FBDC display gives no text console, so they used solid-colour framebuffer "canaries" as the signal.
- **[akvkovalev/LG_Linux_TV](https://github.com/akvkovalev/LG_Linux_TV/tree/364f7fd) [F]** (Russian), the most rigorous Realtek port:
  - Before staging, a guarded Python driver on the TV checks the stock `uname -r`, the SoC, the `/proc/iomem` RAM map and the SHA-256 of every payload file. It runs load→unload first. On execute it disables vendor bus monitors and offlines CPUs 3, 2 and 1, and restores all of that if `kexec` returns.
  - The cmdline carries `netconsole=…` with a static address. A host script collects the kernel log over UDP, and the init prints `LOADER NETWORK READY` markers.
  - The first-stage initramfs is tiny, with a **libc-free PID 1** that polls MICOM command `0xC0` at about 25 Hz through LG's `/dev/sys-misc` ioctl. The full rootfs is fetched over HTTP afterwards. A large initramfs took so long to unpack that the MICOM reset the CPU before PID 1 started.
  - Return to webOS: `sync; reboot -f`, or unplug for 15 s.
  - Their tested config has `NETCONSOLE=y`, `IP_PNP=y` (static), `DEVTMPFS_MOUNT=y` and `BLK_DEV_INITRD=y`.
- **[Va7dimar/lg-tv-native-os](https://github.com/Va7dimar/lg-tv-native-os/tree/29067a9) [F].** On a Realtek K7LP with webOS 6.5.3 and no custom boot, it notes that "a power cycle is not proven recovery because of snapshot boot" (LG's hibernation-style fast start).
- **Community infrastructure [F]:**
  - [webosbrew rooting](https://webosbrew.org/rooting) and [RootMyTV](https://github.com/RootMyTV/RootMyTV.github.io): root, which every project above assumes.
  - [faultmanager-autoroot](https://github.com/throwaway96/faultmanager-autoroot): its README says most current webOS 5–9 firmware is patched, so **do not update the G1's firmware** [I].
  - [throwaway96/webos-kernel-drivers](https://github.com/throwaway96/webos-kernel-drivers): out-of-tree USB-serial modules for stock webOS kernels, and an SoC list that puts O18/O20/O20N/O22 in the LG "LX" family.
  - [debug/serial notes gist](https://gist.github.com/throwaway96/827ff726981cc2cbc46a22a2ad7337a1):
    - Most boards have a 3.3 V UART (edge or 4-pin wafer connector); some models have RS-232 on a DE-9 or 3.5 mm jack.
    - Two USB-serial adapters back-to-back through a TV USB port is another route.
    - The stock bootloader and debug consoles are gated by the TV's debug status, which reads `RELEASE` on our G1 [F + handover]. Our own kernel's `console=ttyAMA0` would not be gated, but it still needs physical access to the pins [I].
- **Not found.** Any public kexec boot on an LX O18/O20/O20N board, or upstream LG1212 support. Mainline has only `lg1312`/`lg1313` reference DTS.

## What this means for the G1

The handover allows only read operations on the TV. Copying a payload, `kexec -l`/`-u` and everything after it change device state, so they all sit behind the owner's separate agreement: the owner is present and can reach the mains, and a recovery route is agreed. Milestone 2 stays entirely on our machine.

```mermaid
flowchart TD
  subgraph M2["Milestone 2: local only, nothing goes to the TV"]
    A[build Image + initramfs + static kexec<br/>write manifest: SHA-256, uname -r, iomem banks]
  end
  R[read-only checks on stock G1<br/>running-config, cmdline, iomem, sysfs]
  A --> G{owner agreement:<br/>owner at the mains,<br/>recovery route agreed}
  R --> G
  subgraph M3["Milestone 3: live trial, only after the gate"]
    B[copy payload to /tmp<br/>verify against manifest] --> C[kexec -l, then kexec -u<br/>load-only dry run]
    C --> D[kexec -l<br/>unbind wdt-detect, mp_enable=0<br/>offline CPU1-3]
    D --> E[kexec -e]
    E --> F[our 4.4 kernel<br/>static ip=, netconsole]
    F --> P[observation 1: PID 1 marker<br/>console or UDP, time after -e]
    E -.-> X[observation 2: any reset<br/>time, power-on reason]
    P --> H[owner cold boot:<br/>unplug at least 15 s]
    X --> H
    H --> V[observation 3: normal webOS<br/>start verified by owner]
  end
  G --> B
```

Milestone 3 succeeds only when observation 1 (the marker from our PID 1) is followed by observation 3 (a verified normal webOS start after the owner's cold boot). A reset (observation 2) is recorded but proves nothing on its own: it can happen before init runs, and its cause on the G1 is unknown.

### Milestone 2: building the kernel and payload

- **Kernel source.** Keep pressing LG for the exact `4.4.84-229.kcl4tv.6` source; the webOS 6 drop lacks `.c` files on both C1 and G1. In the meantime, try the **webOS 5.0 JO-2.0 `linux-4.4-lg115x`** tree that chiaki-lg-fork uses. Check whether it has `lg1k` O20/O20N platform code, `lg1212` DTS, stmmac glue and the MICOM/ucom driver before investing in it [I]. The *Script to check LG kernel source drop completeness* task is the natural place for that check.
- **Config deltas from the TV's `running-config.gz` [I, partly F from C2 and LG_Linux_TV]:**
  - Enable `BLK_DEV_INITRD`, `RD_GZIP` and `DEVTMPFS_MOUNT`.
  - Enable `NETCONSOLE` (plus `NETPOLL`). Keep `STMMAC_ETH`, `STMMAC_PLATFORM` and `IP_PNP` built in (already so in stock).
  - Set a distinct `LOCALVERSION` (`-g1-poc`).
  - Keep `KEXEC` (lets us chain-load later).
  - Leave `MMCOOPS` off, or drop `mmcoops=` from the cmdline: on panic it **writes to the eMMC dump partition**, which breaks the RAM-only rule. Revisit only with the owner, since it is also the one persistent debug channel [F, C1].
  - Avoid `ignore_loglevel`.
- **kexec-tools.** Use 2.0.32, the version C2 proved, as a pinned tarball with SHA-256. Build it **static** for aarch64 and verify the result with `file`. Cross-compile with the Arm GNU 8.2 toolchain we already have, or build in an aarch64 musl container (watch for stale qemu). A static binary avoids C1's bundled-loader approach. Run it from `/tmp` so nothing persists [I].
- **DTB.** Do not ship one in the first test. On arm64, kexec-tools without `--dtb` reuses the running tree from `/sys/firmware/fdt`, as C2 does, and replaces `/chosen` bootargs and initrd [F, C2]. That keeps the per-device DTB out of the repo and guarantees it matches the hardware. Off the TV, diff our private `running.dtb` against the drop's `lg1212-aarch64.dts` to learn what differs. Note the PL011 base address and any watchdog nodes [I].
- **Cmdline.** Build it on the TV at run time from stock `/proc/cmdline`, the way C2 pipes its values over SSH, so no identifiers land in git [I]:
  - **Keep** `hma=`, `vmalloc=`, `use_vmap`/`cma_on`, `ethaddr=`, `chip=`, `emmc_size=` and the other LG fields, `console=ttyAMA0,115200n81`, `devtmpfs.mount=1`.
  - **Drop** `root=`/`rootfstype=`, `quiet`/`loglevel=0`, `snapshot` and `resume=`, which risk our kernel touching the hibernation partition, and `mmcoops=`/`wdtlog=`.
  - **Add** `rdinit=/init loglevel=4 maxcpus=1`, a static `ip=<addr>::<gw>:<mask>::eth0:off`, `netconsole=@<tv>/eth0,6666@<host>/<host-mac>`, and `initcall_blacklist=wdt_detect_init` if that symbol exists in our build.
- **Payload safety, after LG_Linux_TV [I].** Produce a manifest with the SHA-256 of `kexec`, `Image` and the initramfs, the expected `uname -r`, and the expected `/proc/iomem` RAM banks (the expected values come from the read-only checks). The on-TV script, used only in milestone 3, refuses to stage on any mismatch, and its default mode is load→unload only.

### Milestone 3: the RAM-only test

Everything in this section happens only after the owner's agreement for the live trial (see the gate above).

- **Plan for the watchdog.** Expect a reset about 10–22 s after `-e`, as on C1, C2 and both Realtek boards [I]. There are two options:
  - **(a) Race it.** Make the PID 1 marker land within the first few seconds after `-e`, before any reset. The reset is not the way back to webOS: whatever happens, the owner then cold-boots the TV and verifies a normal webOS start. This is the cheapest first test.
  - **(b) Feed it.** Port C2's `micom_pet`, an early initcall sending command `0xC0`. The same command number appears on o22 and on Realtek, which suggests a common LG MICOM protocol [I]. This needs the O20 ucom source or the stock driver's ioctl. Do (a) first.
- **Record three separate observations.** (1) Did the PID 1 marker arrive, and how long after `-e`? (2) Did the TV reset by itself, after how long, and what power-on reason did faultmanager log? (3) After the owner's cold boot, did webOS come up normally? Only (1) followed by (3) meets the milestone. A reset without a marker is a failed trial, not a partial success.
- **Signal.** Use netconsole plus poc-init's UDP broadcast on a dedicated, isolated switch segment:
  - The kernel `ip=` sets the address before init, so poc-init needs no change.
  - Shorten its 3 s interval to about 0.5–1 s so several packets fit before a reset [I].
  - Switch-port link down/up events (the link drops at `-e` and returns when our stmmac probes) are a free secondary signal [I].
  - The panel is not a usable console without LG's display stack [F, C2 and Realtek].
  - UART is the best long-term channel, as both C1 and lg-webos-kexec conclude; it needs the owner's decision on physical access.
- **Pre-`-e` steps on the stock side.** Each of these is optional and lets us undo it if `kexec` returns:
  - Unbind `wdt-detect` if present.
  - Write `0` to `/proc/lg/pm/mp_enable` if present.
  - Offline CPUs 3, 2 and 1, and verify `/sys/devices/system/cpu/online` reads `0`.

  If `kexec -l` fails on the G1, leave the cause open until we have kernel diagnostics; errno alone does not identify it. In upstream 4.4, `kexec_load` returns `EBUSY` when `kexec_mutex` is already held, before any architecture code runs ([kernel/kexec.c L147–156](https://github.com/torvalds/linux/blob/v4.4/kernel/kexec.c#L147-L156)) [F]. Upstream 4.4 also has no arm64 kexec at all, so the G1's is an LG backport whose `machine_kexec.c` is missing from the source drop [F + handover]. Collect `dmesg` from the failed attempt and read `/proc/kallsyms` for the kexec symbols before guessing. A live patch of the running kernel, as C2's module does, is outside milestone 3 and would need its own agreement with the owner [I].
- **Return.** Always the owner's mains cold boot: unplug for at least 15 s, then the owner confirms webOS comes up normally. Read faultmanager's power-on reason afterwards. If the TV already reset by itself, still do the cold boot, because a snapshot (hibernation-style) resume could mask problems (see open question 4) [I].

### What to avoid

- Any write to eMMC. That rules out mounting eMMC ext4 read-write, mounting it read-only without `noload` (journal replay writes), `mmcoops`, `resume=`, and anything under `/dev/mmcblk*`.
- Flashing, or any firmware update.
- `ignore_loglevel`.
- Big initramfs images.
- Wi-Fi for the first signal.
- Unauthenticated shells on a shared LAN.
- Loading out-of-tree modules into the stock kernel unless the test is blocked without one.
- Publishing `/proc/cmdline`, DTB `/chosen` or logs without scrubbing them.

### Open questions

1. Does the G1 reset after `kexec -e`, after how long, and is it the MICOM, SP805 or `wdt-detect`? What is the O20N MICOM keepalive: command `0xC0` over which device or mailbox?
2. Does any public 4.4 drop (webOS 5 `linux-4.4-lg115x`, or LG's answer to our request) contain buildable O20N platform code, the stmmac glue and ucom?
3. Read-only checks on the stock G1:
   - Does `NETCONSOLE` exist in `running-config.gz`?
   - Does `cmdline` contain `snapshot`/`resume=`/`mmcoops=`?
   - Do `/proc/usercalls`, `/proc/lg/pm/mp_enable` and the `wdt-detect` driver exist?
   - What does `/proc/iomem` show?
   - Is a `/dev/watchdog` holder present?
4. Does repeated `cpuAbnormal` have lasting effects, such as fault counters, a switch to the second system slot (p38–p44), or a stale snapshot resume?
5. Is UART reachable on the G1 without invasive disassembly, and will the owner allow it?
