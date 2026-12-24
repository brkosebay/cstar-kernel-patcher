# Starting Linux from a running iOS on Apple A9 and A8

Last checked against our flight records on 23 December 2026 (evening run included).

This describes how the iPad 5 (iPad6,11 / J71t, Apple A9, iOS 16.7.10) leaves a
running, jailbroken iOS and runs Orchard Linux, without DFU mode. The iPod
touch 6 (N102, Apple A8, iOS 12.5.8) uses the same method and is less far along;
its differences are in the last section.

Each claim is marked: **[device]** measured on the device, **[static]** read from
code or a disassembly, **[design]** written but not yet run.

## iOS versions

All runs so far were on iOS 16.7.10 (20H350). iOS 16.7.16 (20H392) for the same
iPad has the same XNU, byte for byte in every core kernel segment, and the same
monitor image (SHA-256 `c463fae0…4691`) **[static, both firmware files
compared]**. Only the bundled drivers differ. For the iOS side that moved one
address the loader uses, a pointer slot in driver data; the loader now finds it
at run time, and that search returned the expected slot on a 16.7.16 iPad
**[device]**. The first start from iOS on 16.7.16 ran on 23 December 2026, to
the desktop, with no cable **[device]**.

The kernel is not at the same physical address on every boot. On one install
of iOS 16.7.16 the device tree was at `0x804a18000` on one boot and at
`0x8040e0000` on another, and the kernel moves with it **[device]**.
Nothing may assume a physical address: the loader takes a fresh
copy of Apple's device tree before every start and m1n1 reads the map from it.

## What works and what does not

iPad 5, A9:

- A tap in an app on the jailbroken iPad starts Linux with no cable attached.
  First run 21 November 2026 **[device]**. It was not complete at that point;
  see the open list.
- Orchard kernel with one extra config option, both cores, systemd on the
  installed root on NVMe (ext4, read-write) **[device, 22 November]**.
- GPU, Wi-Fi, Bluetooth, touch, cpufreq up to 1.8 GHz, battery gauge, charging
  and the AOP (always-on processor) work **[device; AOP, charging and the
  cpufreq fix on 23 November]**. Most of that needs no driver change because m1n1 puts the
  hardware back first; several drivers do carry a patch for the start from iOS
  (see "Hardware after iOS").
- The native display driver takes over the panel iOS left running, and the
  desktop runs on the GPU **[device, 23 December, iOS 16.7.16]**.
- The app is a normally signed app (developer certificate; no private
  entitlements). It is sandboxed, so it asks a small root helper, installed on
  the jailbreak side, to run the loader **[device, 23 December]**.
- Two-core soak: 11.15 million monitor handshakes in 8,673 s **[device,
  19 November]**. That kernel still had the FP-state bug described below; the
  fixed kernel passed 8,368 checksum rounds with no bad result **[device]**.

Open on the A9:

- Sound: the speaker card registers (23 November); playback from an iOS start
  is not recorded as tested.
- Restart from Linux into Linux, through m1n1 and without iOS: tried three
  times with the current patches on 24 December, two worked **[device]**. The
  third hung after the old Linux had stopped, before the new one wrote anything
  to disk. The watchdog reset the iPad (iOS records the reason `wdog`). The
  cause is open; the same kernel starts from iOS. The test used a small helper
  module that keeps the panel lit and arms the watchdog before the jump; that
  still has to move into the kernel.
- User space has 47 bits of addresses on 16K pages, the kernel half stays at
  39. The monitor compares TCR only when it takes the FP handshake, so T0SZ
  holds the inherited value there and the wide one otherwise. On 24 December:
  3.7 million handshakes in one boot, none refused **[device]**.
- The daily Orchard kernel does not carry the option yet. One branch on the
  current Orchard kernel that serves both starts ran from iOS on 23 December
  **[device]**; its start from DFU is not flown.
- The hardware video decoder works after iOS: 300 frames of 720p H.264
  decoded bit-identical to the software decoder **[device, 23 December]**.
- Suspend: one cycle passed, 20 seconds in suspend-to-idle with a timer wake.
  Storage and Wi-Fi came back and the monitor check stayed clean **[device,
  23 December]**. It was refused before (`nvme: controller not stopped for
  sleep: -16`) by a race in our PCIe driver, not by anything iOS leaves: the
  driver looked up a device's port through bus number registers, which a PCI
  rescan clears for a moment. A disk request that completed then never released
  its slot. The fix is not in the patches here yet. Longer sleeps and wake by
  button are not tested.
- Touch ID works after a start from iOS since 24 December, and after a restart
  from Linux. See
  [touchid/README.md](../touchid/README.md).
- The camera driver loads; streaming was not tested (firmware file missing on
  the test system).
- Sound playback and charging were not exercised on 23 December.

## Measured cost

Run of 23 December 2026, iPad 5, iOS 16.7.16, desktop running, CPU at
1.512 GHz **[device]**. The counter is the kernel's own, around the FP save
and the handshake; the trap entry and exit around it are not included.

| Phase | Handshakes | Per second | Each | CPU time, both cores |
|---|---|---|---|---|
| idle desktop, 60 s | 12,565 | 209 | 47.5 ticks, 1.98 µs | 0.021 % |
| two SHA-256 workers, 5 min | 103,364 | 345 | 41.1 ticks, 1.71 µs | 0.030 % |
| six workers on two cores, 2 min | 37,291 | 311 | 43.5 ticks, 1.81 µs | 0.028 % |

No handshake was refused. 58,131 SHA-256 rounds over a 4 MB buffer gave no
wrong result. 256 MB written to NVMe read back correctly. There is no
comparison with a start from DFU of the same kernel yet.

## The SEP after iOS

Read on 23 December after a start from iOS, with nothing sent to the SEP
**[device]**:

| What | Value | Reading |
|---|---|---|
| PMGR power state of the SEP | `1400034f` | target on, actual state 4 (clock-gated), automatic gating on. With sepOS running after a cold boot the word is `4f0000ff` |
| SEP CPU control (`+0x44`) | `0` | the register that holds the run bit |
| `+0x28`, `+0xb88` | `0` | |
| both mailbox status words | `00023301` | both directions empty |
| TZ0, TZ1 | ranges as in the device tree, locked | SEP memory still protected |

XNU's shutdown path tells sepOS "shutdown" before the loader's hook runs. sepOS
stays alive: on 24 December it answered the wake message, the keystore, the
fingerprint service and a match, all through the buffers of iOS **[device]**.

An earlier version of this page read them as a stopped SEP. That was wrong.
State 4 is "clock-gated", and iOS leaves automatic clock gating on for this
domain, so a SEP that is alive and idle looks the same. The values do show that
no message is waiting in either direction. The registers `+0x28`, `+0x44` and
`+0xb88` have no reference reading from a boot with sepOS running yet.

## The problem

On A7 to A9, iBoot loads a monitor at EL3 (WatchTower, also called KPP) before
XNU. It cannot be removed from a running system, and it keeps running after iOS
is gone. It does three things that matter **[static, A9 monitor of 16.7.10]**:

1. On every IRQ that passes through EL3 it turns FP off for user space
   (`CPACR_EL1 = 0x100000`), records that core's `TTBR1_EL1`, and arms a trap on
   the next access to `CPACR_EL1`.
2. When the kernel writes `CPACR_EL1` (XNU does this to turn FP back on), the
   write traps to the monitor. On about one trap in eight it compares
   `SCTLR_EL1[31:0]`, `TCR_EL1`, the raw `TTBR1_EL1` and `VBAR_EL1` with the
   values XNU had at lockdown. On other traps it walks one step of the page
   tables under `TTBR1`, or hashes part of the protected kernel pages.
3. A failed check sets a flag that never clears. From then on every handshake is
   refused and user space has no FP for the rest of that boot.

`TTBR0_EL1` and `MAIR_EL1` are never read. The value written to `CPACR_EL1` is
never read either; only the access matters.

So a kernel that takes over from XNU must keep XNU's `TTBR1`, `TCR` and `SCTLR`
values, must show XNU's `VBAR` at the moment of the handshake, must leave XNU's
protected pages and page tables intact, and must do the handshake itself.

## The answer: C\*

Linux runs as a tenant of XNU's own root page table **[device]**.

- **Same registers.** `TTBR1_EL1`, `TCR_EL1` and `SCTLR_EL1` keep XNU's exact
  values for the life of the system, on every core.
- **Linux in the free slots.** XNU's root table has 8 slots on the A9 (16K
  pages, 36 bits per slot) and uses three. Linux puts its kernel mappings in the
  others. `CONFIG_ARM64_CSTAR` changes the VA layout, the early mapper and the
  places that assume Linux owns the root.
- **Rules for Linux's tables** (the monitor walks all slots): table pages must
  lie inside the memory window XNU was booted with, every leaf has UXN set, no
  block at level 1, no level-3 entry of type `0b01`.
- **Own vectors, except at the handshake.** Linux uses its own `VBAR_EL1`. The
  handshake gate masks interrupts, sets `VBAR_EL1` to XNU's value, executes
  exactly `msr cpacr_el1, x0`, and restores `VBAR_EL1`.
- **Lazy handshake.** The gate runs on the user-space FP trap (ESR class 0x07),
  then the trapped instruction is retried. There is no other read or write of
  `CPACR_EL1` in the kernel; a build check fails the image if one appears.
- **FP state.** The monitor uses SIMD registers during its checks and does not
  preserve them. The kernel saves the user FP state and drops it from the CPU
  before the handshake, with preemption off. Without this about 1 % of checksum
  runs were wrong **[device]**.
- **Off under C\*:** KPTI, kexec, CPU hotplug.

Cost in memory: XNU's kernel image, its root page and every table page reachable
from XNU's three slots stay reserved, about 45 MB **[device]**. m1n1 passes them
to Linux as a bitmap, one bit per page.

## The sequence

1. **Access.** The user jailbreaks (Dopamine on the iPad). The loader takes
   kernel read, write and allocation from the jailbreak. It ships no exploit.
2. **Stage.** m1n1 and Apple's device tree are held in wired memory.
3. **Park CPU1.** See below.
4. **Leave XNU.** The loader hooks XNU's own shutdown path at three or four
   places and records the original bytes in a checksummed record. Then it asks
   iOS to restart. XNU shuts its drivers down and, at the last step, jumps to a
   small routine that turns the MMU off, copies m1n1 to its place and enters it.
5. **m1n1 (Orchard's, with a warm entry).** It records `TTBR1`, `TCR`, `SCTLR`
   and `VBAR` first, keeps XNU's translation settings while it runs, restores
   the hooked places from the record, builds the bitmap of pages to keep, and
   puts the hardware back in the state iBoot leaves (next section). It runs
   Orchard's normal device-tree preparation and adds the C\* properties.
6. **Kernel.** Loaded from the boot entry on NVMe, placed away from the kept
   pages, and started.

The hooked places must be restored before Linux runs for long. The monitor
hashes those pages; with the hooks left in, runs failed after 190,000 to 300,000
handshakes **[device]**. One full pass of the monitor over its pages takes about
1.27 million handshakes, so a short clean run proves nothing.

## CPU1

The reset address of each core is locked to the monitor, so a core that has been
powered off cannot be started at our code. CPU1 is therefore never powered off
**[device]**:

1. The loader asks XNU to take CPU1 offline the normal way (`processor_exit`).
   XNU moves its work away and removes it from the scheduler.
2. Just before the platform driver would cut power, XNU calls a method on the
   CPU object. For CPU1 only, that method points at our routine.
3. CPU1 goes to an identity-mapped holding pen, turns its MMU and caches off,
   writes "parked" into a mailbox in physical memory and waits.
4. The loader puts the CPU object back as it was.
5. m1n1 gives CPU1 a stack and an entry address through the mailbox and wakes
   it. CPU1 joins m1n1's normal table of waiting cores and Linux starts it the
   usual way.

In Linux, CPU1 makes no `CPACR_EL1` access during bring-up. Its first handshake
is its first user-space FP trap, through the same gate as CPU0.

## Hardware after iOS

The design rule: one place for these fixes. m1n1's warm entry puts the machine
back in the state iBoot leaves, from data per device, and the drivers stay as
they are for a start from DFU. A driver patch is the last resort, for state
m1n1 cannot produce (the SEP cannot be restarted, so its driver must attach to
a running one). The proposed layout of that warm entry, its operations and the
data a device supplies are in [M1N1-WARM-ENTRY.md](M1N1-WARM-ENTRY.md).

We are not there yet. On the A9 the kernel series still has patches for the
idle controls, cpufreq, the AOP, the PCIe storage controller, the charger and
the display. The plan is to move them: register state into m1n1, coprocessors
(AOP, SmartIO) by reloading their firmware from m1n1, the display by matching
iBoot's state. The moves are not flown; the fixes in the table below are, in
the place the table names. What iOS leaves behind on the A9, and
today's fix **[device unless marked]**:

| Hardware | What iOS leaves | Fix | Where |
|---|---|---|---|
| NVMe | PCIe clock parked on 24 MHz, three PLLs off; the controller fails its first read of host memory | restore the clocks | m1n1 |
| GPU | hold bits set in the voltage sequencer; the SoC locks up when the GPU starts | release them | m1n1 |
| GPIO | ten pins armed as interrupts; one stormed CPU0 | disarm them | m1n1 |
| CPU idle | idle controls differ from the cold values; first deep idle never returns | write the cold values on each core | kernel |
| cpufreq | voltage controller (APSC) left off; the cluster stays on a low clock | re-enable | kernel. An attempt to do it in m1n1 froze before Linux twice and was reverted; the cause was not found |
| Touch | needs calibration data from the device tree step | run Orchard's normal step | m1n1 |
| Charger | input-suspend bit left set; also an input limit from the wrong USB identity | clear the bit at probe; use Orchard's USB identity | kernel; m1n1 |
| SmartIO | still running | quiesce its mailboxes, then stop its CPU; the step runs, its effect was not checked separately | m1n1 |
| AOP | still running, with SPI channels active | m1n1 stops the channels, checks the stopped state and passes a certificate; the driver then takes the AOP over. Crashed on 22 November, works since 23 November | m1n1 and kernel |
| Display | pipe left running | m1n1 hands the scanout off in the cold state; the native driver takes the live panel over (23 December) | m1n1 and kernel |

## Differences on the A8 (iPod touch 6)

- 4K pages, 38-bit addresses, a root table of 256 slots of 1 GiB. XNU uses 18
  of them **[static, device]**.
- The monitor accepts 2 MiB blocks and rejects 1 GiB blocks **[static]**.
- The loader (Amethyst's kernel access) writes no kernel code; it redirects the
  saved state of CPU0 **[device]**.
- State on 25 November: Linux starts from iOS to a shell over USB on one core,
  from RAM; later the same day the display driver took over the screen and PCIe
  enumerated **[device]**. Open: storage, the second core, install. A computer is
  still needed on the iPod.

## A different chip

The A10 and A11 have no such monitor. A hardware lock (KTRR) protects kernel
code instead, and the reset path re-applies it. This method does not carry over;
that work is separate and not solved.
