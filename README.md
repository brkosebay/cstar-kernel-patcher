# cstar-kernel-patcher

Start Linux from a running, jailbroken iOS on Apple A7 to A9 devices, without
DFU mode and without a computer.

On these chips Apple's monitor at EL3 (WatchTower, also called KPP) keeps
running after iOS is gone. **C\*** is a Linux kernel option under which Linux
lives inside XNU's own page-table root and keeps the monitor satisfied, so
ordinary user space with FP and SIMD runs.

This is experimental, work in progress, and the layout will change. It is the
working place for a method that should cover as many devices as possible.
Coordination: [OrchardLinux/orchard#994](https://github.com/OrchardLinux/orchard/issues/994).

## State

| Device | Chip | iOS, access | State |
|---|---|---|---|
| iPad 5 (J71t) | A9, 16K pages | 16.7.10 and 16.7.16, Dopamine | Starts from a tap with no cable; both cores, NVMe root, GPU, Wi-Fi, Bluetooth, touch, AOP, charging. Open: native display, audio untested, suspend |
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

The patch series are a record of what ran, exported from our working branches.
They do not apply to current Orchard main. Bringing them onto the current
kernel is the first item of the plan.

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
