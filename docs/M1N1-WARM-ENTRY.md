# The m1n1 warm entry: proposed layout

Proposal, 23 December 2026. The warm entry exists and has run (see
[`m1n1/`](../m1n1/README.md)); the layout described here does not exist yet.
Today the same work is done by code written per step for the iPad 5 and the
iPod touch 6.

## Purpose

m1n1 is the one place where the machine is put back into the state iBoot
leaves, so that the kernel and its drivers are the same as for a start from
DFU. Everything a device needs for that should be **data**, not code, so that
porting a device means writing a table.

What stays outside m1n1:

- the C\* option in the kernel, because the monitor never goes away;
- the driver of a coprocessor that cannot be restarted (the SEP).

## Order of the warm entry

Each stage has one job and a fixed place. A device supplies data for stages 3
to 6; stages 1, 2, 7 and 8 are the same for every device of a chip family.

| Stage | Job | Per-device input |
|---|---|---|
| 1. Capture | Record `TTBR1`, `TCR`, `SCTLR`, `VBAR`, `MAIR` before anything else. Keep XNU's translation settings while m1n1 runs. | none |
| 2. Hand-over record | Read the record from the iOS side, check its checksum. Restore the places the loader changed in XNU and verify them. Build the map of pages to keep. | the record |
| 3. Secondary cores | Adopt a parked core through its mailbox, or start it through the reset hook. Put per-core registers in the cold state on each core. | core table, per-core register list |
| 4. Quiesce | Stop what iOS left running and nothing may keep running: interrupt sources, DMA, timers. | list of interrupt pins, list of blocks to stop |
| 5. Normalise | Restore registers to their cold values. Power-cycle domains that can be reset that way. | register table, domain list |
| 6. Coprocessors | Per coprocessor: stop, reload firmware, leave it as iBoot leaves it. Or mark it "running" for the kernel when it cannot be restarted. | coprocessor table |
| 7. Device tree | Orchard's normal preparation, then the C\* properties: registers of stage 1, pages to keep. | none |
| 8. Boot | Load the boot entry from the device and start the kernel, away from the kept pages. | none |

Stage 4 before stage 5 matters: a block must be quiet before its clocks or
power are changed. On the A9, SmartIO had to be quiesced at its mailboxes
before its CPU was stopped.

## The operations

A small fixed set. If a device needs something that is not in the set, the set
grows by one operation, for everyone.

| Operation | Meaning | Used on the A9 for |
|---|---|---|
| `write32 addr value mask` | set a register to its cold value | voltage sequencer mode, clock sources, PLL5 for the GPU, PMGR save latch |
| `wait32 addr mask value timeout` | wait for a status | PLL lock, power state reached |
| `percpu write` | the same, executed on every core | idle controls |
| `pin_irq_off pin` | disarm a pin left as an interrupt | ten pins; one stormed a core |
| `domain_cycle name` | power a domain off and on | not used yet; the general tool for blocks with no state worth keeping |
| `domain_on name` / `domain_off name` | leave a domain as iBoot does | SPI0 for the AOP, the GPU left off |
| `iop_stop name` | quiesce and stop a coprocessor | SmartIO |
| `iop_reload name firmware` | stop, load a clean firmware image, leave it ready to start | proposed for AOP and SmartIO |
| `display_match` | put the display pipe in the state iBoot leaves | scanout hand-off exists and the native driver takes over after it; the kernel side still carries an adoption patch |

## Per-device data

One file per board, compiled into m1n1 (or read from the boot partition). A
sketch, not a format decision:

```
board j71t
chip  s8003

core 1 parked mailbox

percpu write ACC_CFG   <cold value> <mask>
percpu write CYC_OVRD  <cold value> <mask>

pin_irq_off 12 14 ...

write32 0x20e0a0000 <cold value> <mask>     # voltage sequencer hold
write32 <pcie clock source> <cold value> <mask>
wait32  <pll2 status> <lock> <lock> 10ms

iop_stop   smartio
iop_reload aop /firmware/aop.bin
display_match
```

Most of the table can be generated: take a snapshot of the registers after a
start from DFU and one after iOS, and the differences are the `write32` lines.
That tool exists for power domains only; pins, clocks and the interrupt
controller are to be added ([PLAN.md](PLAN.md), step 3).

Per iOS build, not per board: the segment table of the kernelcache (addresses,
sizes, checksums), used to verify that XNU's protected pages are intact.

## Where today's fixes would go

From the driver patches in [`kernel/devices/`](../kernel/README.md) and the
m1n1 steps that already exist:

| Today | Proposed |
|---|---|
| m1n1: GPIO interrupt modes off | `pin_irq_off` lines |
| m1n1: voltage sequencer, clock sources, PLL5, PMGR latch | `write32` and `wait32` lines |
| kernel: CPU idle controls | `percpu write` in m1n1 (written on a branch, not flown); then drop the kernel patch |
| kernel: cpufreq voltage controller left off | open. Running m1n1's cold CPU frequency setup on the warm path froze before Linux twice and was reverted; the cause is not known. Needs a device test of the kernel's shorter sequence in m1n1 |
| kernel: PCIe storage controller reset | probably drop; the clocks were the fix. Else `domain_cycle` |
| kernel: charger input left suspended | stays in the driver for now. m1n1's I2C code has never run on an A-series chip and cannot address the charger's 16-bit registers. The driver's fix is keyed on the bit itself, so it is already a general fix |
| m1n1 and kernel: AOP hand-off to a running AOP | `iop_reload`; the kernel then starts it as on a cold boot |
| m1n1: SmartIO stop | `iop_stop`, later `iop_reload` |
| m1n1: display scanout hand-off; kernel: display adoption | `display_match` |

## Open questions

- **Clean firmware.** `iop_reload` needs an unmodified firmware image on the
  device. The copy in memory was changed by running. Candidates: the files
  Orchard's firmware recipe already extracts for the root file system, read
  from the boot partition.
- **Chips outside the SoC** (power management, charger) have no reset line we
  control. They need bus access from m1n1 or stay in the driver.
- **The display** is set up by iBoot on a cold start and Linux inherits it. A
  reset is not an option; m1n1 must reproduce iBoot's state exactly.
- **Order constraints** between table lines. A flat list in file order may be
  enough; if not, stages need named sub-steps.
- **How much of this m1n1 should own.** Henrik's note in
  [orchard#994](https://github.com/OrchardLinux/orchard/issues/994) lists what
  m1n1 does today on a cold start (own page tables, heap after the kernel
  data, cores arriving at its reset vector). The warm entry changes all three,
  and that has to be agreed for Orchard's m1n1, not only here.
