# Plan

Proposed, 23 December 2026. Nothing below is done unless it says so.

## Goal

One method to start Linux from a running iOS on A7 to A9, that a person with
another device can port by supplying data, not by patching drivers.

Three layers. Only the last changes per device:

1. **C\* core in the kernel.** Fixed for a page size. It is the one kernel
   change that cannot be avoided, because the monitor stays.
2. **m1n1 warm entry.** One mechanism that puts the machine back in the state
   iBoot leaves: restore registers, power-cycle a power domain, reload a
   coprocessor's firmware, adopt a parked core.
3. **Data per device** for layer 2, and per iOS build for the loader.

Design rule: a fix for state that iOS leaves behind goes into layer 2. A driver
patch is the last resort. If a driver does need a change, it should be a
general fix that also runs on a start from DFU, so there is one code path.

## Steps

### 1. C\* on the current kernel

The series here apply to an Orchard base from November. Bring the core and the
iPad patches onto the current combined iPad kernel, as a config fragment that
leaves the normal build unchanged, and pass the image check (no access to
`CPACR_EL1` outside the gate). In progress; not built yet.

### 2. Empty `kernel/devices/`

The layout this moves towards is in [M1N1-WARM-ENTRY.md](M1N1-WARM-ENTRY.md).

Today the iPad needs these driver patches for a start from iOS. Where each
should go:

| Patch | Move to |
|---|---|
| CPU idle controls | m1n1, per core (it already does this on the A8) |
| cpufreq voltage controller left off | m1n1 |
| PCIe storage controller reset | probably drop: restoring the clocks in m1n1 was the fix |
| Charger input left suspended | m1n1, or a general fix in the charger driver |
| AOP take-over | m1n1 reloads the firmware and the driver starts it as on a cold boot |
| Display adoption | m1n1 matches the state iBoot leaves |

SmartIO gets the same treatment as the AOP. Open question for both: where m1n1
gets a clean copy of the firmware on the device.

The SEP cannot be restarted, so its driver has to attach to a running one. The
current Touch ID driver already handles the SEP going to sleep and waking, which
is close to this case. To be checked.

### 3. A diff tool for layer 3

Take a snapshot after a start from DFU and one after a start from iOS, and
print the differences as m1n1 data. Power domains exist today; add pins,
clocks and the interrupt controller.

### 4. The hand-over format

One record passed from the iOS side to m1n1, and on to Linux. From our method
and the A7 method of @thisiscamk it needs at least:

- header: version, length, checksum; board, chip, iOS build;
- XNU's register values: `TTBR1`, `TCR`, `SCTLR`, `VBAR`, `MAIR`;
- the address map: slide, virtual and physical base, the root table;
- the pages to keep;
- the places the loader changed in XNU: address, original bytes, who restores
  them;
- each secondary core: parked with a mailbox, or to be started through reset;
- how iOS was left: shutdown path or sleep;
- loader inputs: device tree, framebuffer, where the kernel comes from.

### 5. The iOS side

Add the loader and the app. Then take the safety practice of the A7 method:
check the device and iOS build, hash and read back what was staged, an attempt
lock, a battery and temperature check. Our path has no way back to iOS once XNU
shuts down, so these checks matter.

### 6. Measure

The time per monitor handshake and the CPU cost in Linux are not measured.
Measure both, on one and two cores, before quoting a cost.

### 7. More devices

- iPod touch 6 (A8): storage, second core, install.
- A7: compare with the A7 method. It keeps Linux's own page tables and switches
  into XNU's state per FP use; C\* never switches. Find out whether C\* runs
  under the A7 monitor.
- A10 and A11 have no such monitor but a hardware lock on kernel code. Out of
  scope here.

## Open questions

- Does the sleep and wake path, which the A7 method uses to leave iOS, work on
  the A9? It would give a way back to iOS on failure.
- Can one kernel image serve both a start from DFU and a start from iOS? A
  branch for that is built and not flown.
