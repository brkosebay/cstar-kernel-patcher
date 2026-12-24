# cstar-kernel-patcher

Start Linux from a running, jailbroken iOS on Apple A7 to A9 devices, without
DFU mode and without a computer.

## Where it stands (24 December 2026)

On an iPad 5 with a jailbroken iOS 16.7, a tap in an app starts
[Orchard Linux](https://github.com/OrchardLinux/orchard) with the Omarchy A
desktop. No DFU mode, no computer.

- **Works:** both CPU cores, GPU, display, touch, Wi-Fi, Bluetooth, storage,
  sensors, H.264 video, and Touch ID with the fingers enrolled in iOS, ready
  at boot. Touch ID in iOS keeps working afterwards. This is Linux 7.4.
- **New, not reliable yet:** restarting Linux into Linux without going through
  iOS. It worked twice, with Touch ID, in about 40 seconds until it is back on
  Wi-Fi. The third time it hung after the old Linux had stopped; the hardware
  watchdog reset the iPad into iOS. The cause is not known yet.
- **New:** programs get 47 bits of address space as with an ordinary 16K
  kernel, up from 39. Ladybird did not start without it (`kernel/current/0012`).
- Of the starts from iOS on 7.4 so far, one hung early in Linux; the likely
  cause is fixed (`m1n1/a9/0041`).
- **Not done:** sound output is untested, suspend has passed one short cycle.
- **Other devices:** the A8 (iPod touch 6) reaches a shell. Work in progress.

**This is not an installer yet.** The kernel, the m1n1 patches, the tools and the
documentation are here. The iOS app and its loader are not public yet, so you
cannot repeat the start with this repository alone.

## How it works, in short

On these chips Apple's monitor at EL3 (WatchTower, also called KPP) keeps
running after iOS is gone. **C\*** is a Linux kernel option under which Linux
lives inside XNU's own page-table root and keeps the monitor satisfied, so
ordinary user space with FP and SIMD runs.

This is experimental, work in progress, and the layout will change. It is the
working place for a method that should cover as many devices as possible.
Coordination: [OrchardLinux/orchard#994](https://github.com/OrchardLinux/orchard/issues/994).

## State per device

| Device | Chip | iOS, access | State |
|---|---|---|---|
| iPad 5 (J71t) | A9, 16K pages | 16.7.10 and 16.7.16, Dopamine | Starts from a tap with no cable; both cores, NVMe root, GPU, Wi-Fi, Bluetooth, touch, AOP, charging. Native display, sensors, H.264. Suspend passed one short cycle. Touch ID ([touchid/](touchid/README.md)). Linux restarted into Linux once. Open: sound output untested |
| iPod touch 6 (N102) | A8, 4K pages | 12.5.8, Amethyst | Shell over USB on one core, from RAM, with a computer. Open: storage, second core, install |

- [docs/METHOD.md](docs/METHOD.md): how it works, and the evidence.
- [docs/WATCHTOWER.md](docs/WATCHTOWER.md): what the A9 monitor of iOS 16.7.10
  checks, from reversing it. Section 9 is the list a kernel must hold true.
- [docs/PORTING.md](docs/PORTING.md): the steps for another device, with what
  to check at each.
- [docs/M1N1-WARM-ENTRY.md](docs/M1N1-WARM-ENTRY.md): proposed layout of the
  m1n1 warm entry, so that hardware fixes are data per device and drivers stay
  unchanged.
- [docs/PLAN.md](docs/PLAN.md): what comes next.

## What is here

- [`kernel/`](kernel/README.md): the kernel patches.
  - `core/`: the C\* option itself (`CONFIG_ARM64_CSTAR`). The same for every
    device of a page size.
  - `devices/`: driver patches that exist today for a start from iOS. The plan
    is to empty this directory (see the plan).
  - `configs/`: the C\* configuration for 16K and 4K.
- [`m1n1/`](m1n1/README.md): the warm entry on Orchard's m1n1, for the A9 and
  the A8.
- `ios/`: the loader and the app. Not added yet.
- `handover/`: the hand-over format between the iOS side, m1n1 and Linux. Not
  written yet; requirements are in the plan.
- `docs/`: the method and the plan.
- [`a10/`](a10/README.md): the attempt to do the same on the A10 (iPhone 7),
  where a hardware lock (KTRR) replaces the monitor. No way was found. The
  full research notes are there for anyone who wants to continue.

## Patching a kernel

`kernel/current/` holds the generic C\* patches for the current Orchard kernel
(the commit in `BASE.txt`). `tools/cstar.py` puts them on a tree and checks the
result:

```sh
tools/cstar.py check  LINUX_TREE --ref origin/main   # do they still apply? changes nothing
tools/cstar.py apply  LINUX_TREE                     # on a new branch
tools/cstar.py verify BUILD_DIR                      # options, and the monitor's register rules
```

Add the C\* fragment to the defconfig of the page size: `orchard_cstar.config`
with `orchard_apple16k_defconfig` (A9), `orchard_cstar4k.config` with
`orchard_apple4k_defconfig` (A7 and A8). The 16K kernel runs on the
iPad 5 as Linux 7.4. The 4K kernel ran on the iPod touch 6 as Linux 7.3; its
7.4 version is built and checked, not yet run. The 4K layout
is written for the root table of iOS 12: Linux takes slots 1, 2 and 129 to 191
of 256 and stops at entry when one of them is in use.

How this becomes part of Orchard, so that nobody has to patch, is in
[docs/ORCHARD-INTEGRATION.md](docs/ORCHARD-INTEGRATION.md).

`kernel/core/` and `kernel/devices/` are the older series as they ran in
November. They are a record and do not apply to current Orchard main.

## Rules of this repository

- No Apple binaries, firmware or images. Addresses, sizes and checksums of
  one's own device's kernel are data and are allowed. The research notes quote
  short annotated excerpts of disassembly, for analysis only.
- No exploits. The user jailbreaks first; the loader uses the jailbreak's
  kernel access.
- Commits follow Orchard's rules: one topic each, `Assisted-by: LLM` when an
  LLM helped, `Signed-off-by` of the author.
- Every claim in the documents says whether it was measured on a device, read
  from code, or not yet run.

## Licence

GPL-2.0-only, see [LICENSE](LICENSE). The m1n1 patches are changes to m1n1 and
carry m1n1's licence (MIT) as well.
