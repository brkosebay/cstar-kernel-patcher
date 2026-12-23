# Kernel patches for starting Linux from a running iOS (C*)

`CONFIG_ARM64_CSTAR`: Linux runs inside XNU's TTBR1 root table and stays within the rules of Apple's EL3
monitor. These are existing commits, copied unchanged from the Orchard hardware repository.

- `core/`: the generic C* patches.
- `devices/a9-ipad5/`, `devices/a8-ipod6/`: device and driver patches for state that iOS leaves behind.
- `configs/apple-16k/`, `configs/apple-4k/`: `cstar.fragment` and the resolved `config-cstar`.

## Base

Kernel 7.3.0-rc1: Linux `v7.3-rc1` (`cee9395acd80`) plus the Orchard series, which starts with
HoolockLinux `hoolock` (`6831bc701a6c`).

| Target | Orchard base commit | Public ancestor | Config |
|---|---|---|---|
| iPad 5 (16K) | `43ca810e` (`rc-orchard04g`), 16K series | `1aa4902e` | `configs/apple-16k` (from `cstar-orchard-2`) |
| iPod touch 6 (4K) | `453320f1` (`n102-install-adbe-chg`), 4K series | `8df73c1c` | `configs/apple-4k` (from `cstar-a8-2`) |

The two base commits were on no remote branch when this was collected.

The iPod base also needs `drm/0013` (A8 display pipe) as regenerated in `cstar-a8-2` commit `46dd80db`, so
that it applies over the adoption report. That patch is general A8 support and is not included here.

## Apply order

The patches of `core/` and `devices/` interleave, because the timing patch is written on top of the A9 idle
patch. `series` in each directory gives that directory's own order. The combined order is:

- iPad 5: core `0002`–`0005`; a9 `0006`; core `0007`, `0008`, `0010`; then the rest of the a9 series.
- iPod 6: core `0002`–`0005`; a8 `0006`; core `0007`, `0008`; a8 `0009`; core `0010`; then the rest of the
  a8 series.

Both orders were checked for `cstar.c`, `cstar.h` and `cstar-gate.S` only, not against a full kernel tree.
Neither combination was built as listed here: the iPad 5 builds never had `0010`, and the flown iPad 5 builds
never had `0008`.

## core/

"Ran" means on a device, as part of a C* kernel. Sources: our flight ledger, experiment notes and flight logs (not
published here).

| Patch | What it does | From | Ran |
|---|---|---|---|
| `0002` ARM64_CSTAR | Run inside the inherited TTBR1 root | `cstar-orchard-2` `27905794` (first `cstar-orchard-1` `b9254476`, `50b081d7`) | iPad 5 yes, iPod yes |
| `0003` EL0 FP gate | Enable user FP through the monitor's `CPACR_EL1` handshake, with the FP-save fixes | `cstar-orchard-2` `27905794` (`ced81a37`, `6ea0234b`, `4de986fc`) | iPad 5 yes, iPod yes |
| `0004` secondary check | Check the inherited registers on secondary CPUs | `cstar-orchard-2` `27905794` (`3b05f050`) | iPad 5 yes; iPod not known (one core) |
| `0005` suspend-to-idle | s2idle without CPU hotplug or `CPU_PM` | `cstar-orchard-2` `27905794` (`cdb752d1`, numbered `0006` there) | iPad 5 yes; iPod not known |
| `0007` monitor timing | Count and time the monitor handshakes | `cstar-a8-2` (`8b4dcc07`; same content as `debug/0001` of `cstar-orchard-2`) | iPad 5 yes, iPod yes; counter readings not known |
| `0008` 4K root | 4K pages, 38-bit VA, 256 slots (A8) | `cstar-a8-2` `b50db6e1`, `863d0bbe` | iPod yes; iPad 5 not known |
| `0010` FP SIGILL | Send SIGILL only for a handshake that makes no progress | `cstar-a8-2` `1df00e9c` | iPod yes (short test); iPad 5 not known |

## devices/a9-ipad5/

| Patch | What it does | From (`cstar-orchard-2`) | Ran on iPad 5 |
|---|---|---|---|
| `0006` idle controls | Put the A9 idle controls in the cold-boot state | `ed104ef2` (`807d73db`) | yes |
| `0001` cpufreq APSC | Enable APSC that the previous OS left disabled | `bd3110f1` | this version no; the older C*-only version (`61fb0e14`) yes |
| `0041` storage controller | Reset the S8003 NVMe controller left enabled by iOS | `3de10611` (`1cdce9f5`) | yes |
| `0039` charger | Resume a charger input that iOS left suspended | `e286a08b` (`f372a88e`) | yes |
| `0025` AOP handoff | Finish the AOP warm handoff certified by m1n1 | `3b6a330d` (`9cec51aa`) | yes |
| `0026` AOP mailbox | Map the mailbox words the handoff gate reads | `3b6a330d` (`115236f7`) | yes |
| `0002` display log | Report live pipe state when display adoption fails | `5d7512d8` debug layer (`26284eda`) | built in; report printed: not known |
| `0003` NVMe log | Report the boot-from-host marker on a ready timeout | `5d7512d8` debug layer (`a5c99b3c`) | built in; message printed: not known |

## devices/a8-ipod6/

| Patch | What it does | From (`cstar-a8-2`) | Ran on iPod touch 6 |
|---|---|---|---|
| `0006` A9 idle controls | Prerequisite of `0009`; same file as in `a9-ipad5` | `cstar-orchard-2` `ed104ef2` | built in; does nothing on A8 without `0009` |
| `0009` A8 idle controls | Extend the idle setup to the A8 cores | `78e3b86f` | yes |
| `0011` idle report | Report idle controls only for CPUs that ran | `1df00e9c`, `b3a9a32b` | yes |
| `0011` display log | Report live pipe state when display adoption fails | `26284eda` | yes |
| `0014` display takeover | Take over the T7000 pipe as iOS leaves it | `78e3b86f` | yes |

A8 storage does not work yet from iOS; no storage patch is included.

## Version choices

Where branches differ, `cstar-orchard-2` and the `-2` branches win. The diffs here are identical to the
`cstar-orchard-1` ones that ran, except the cpufreq patch, which no longer depends on C* and has not run. The
commit messages gained `Assisted-by: LLM` and the author's `Signed-off-by`.
`cstar-orchard-2` as a whole was built but not flown.
