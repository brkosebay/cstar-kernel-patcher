# A10: starting Linux from iOS under KTRR. No way found.

This is the record of an attempt to start Linux from a running iOS on an
iPhone 7 (iPhone9,3 / D101AP, Apple A10 T8010, iOS 14.1 18A8395), without DFU
mode. It did not succeed: **m1n1 was never entered from iOS.** The notes are
published in full so that others can continue. "No way found" is the result;
"impossible" is not claimed, and the section "Open ends" lists what was never
run.

Everything in [`notes/`](notes/) is as written during the work, 48 files,
about 25,000 lines: every measurement, register value, dead end and idea. Only
device identifiers and local paths were removed. Later notes correct earlier
ones; where they do, this page says which is later. `notes/A10-WARM-JUMP-LEDGER.md`
is the log of the device runs and the best place to start. Some links between
notes point to folders that are not published.

A citation here is `file:line` in `notes/`. LEDGER = `A10-WARM-JUMP-LEDGER.md`,
KTRR = `a10-ktrr-locked-20261126.md`.

## Why the A9 method does not carry over

The A9 has a monitor at EL3 that can be kept satisfied (see the rest of this
repository). The A10 has no such monitor. Instead:

- A memory-controller lock (AMCC) makes a physical range read-only for every
  bus master. Measured: lock register `0x2000007ec` = 1, range
  `[0x802dd4000, 0x804f04000]` on the run of 13 December (LEDGER:215, 239).
- Each core has its own lock (KTRR) on the same range,
  `[0x802dd4000, 0x804efffff]`: no instruction fetch at EL1 from outside it
  once locked, and no write into it. The two ranges leave no writable page in
  the CPU range (LEDGER:215).
- The reset address of each core is written and locked by iBoot. Read back as
  `0x102000803594001` with the lock bit set (KTRR:3035-3036). The reset vector
  it points at lies inside the AMCC range (LEDGER:219).
- The reset path re-applies the core's lock on every reset, including a wake
  from sleep, before it reads anything writable. The one writable input read
  before the lock is a flag (`lockdown_done`); zero makes the core spin, it
  does not skip the lock (KTRR:406-412).
- The routine that can turn the MMU off sits one page above the executable
  range (range ends `K+0x76bfff`, the routine is at `K+0x76c000`), so it can
  run only with the MMU off
  (`swarm2-protected-rop-bootloader-20261213.md`:43-52).

To enter m1n1 a core must execute our code with the MMU off. After the lock
that is refused; before the lock we found nothing we can change.

## What was reached

These work on the retail phone, from the jailbreak's kernel access (Taurine):

- Kernel read and write; device registers and kernel data mapped into a user
  process.
- External debug of CPU0: halt, restart, and halt-after-reset all work
  (debug block `0x202210000`, halt register `0x202240000`) (KTRR:2798-2813).
- A finite ROP chain on CPU0 that ran and returned (LEDGER:200-201).
- Our code running inside four coprocessors: the AOP (hooked with exact
  restore; 25,609 callbacks across a real sleep), the PMP, the GPU firmware
  and SmartIO
  (`a10-aop-sleep-entry-20261210.md`:14-22; LEDGER:205-212, 228-238).

## The routes, and where each stops

### 1. The lock itself and the reset path

Read statically and then measured. The AMCC lock is 1 before and after sleep
(LEDGER:239). The reset address stays locked before, during and after a held
low-power state, and after a caught core-warm reset (LEDGER:213, 216). The
lock bits of the reconfiguration engine are sticky (LEDGER:212). Aliases of
DRAM at +2 and +16 GiB show nothing; at +4 and +8 GiB the AMCC panics
(LEDGER:214).

Stops because: a core would have to be redirected before its lock writes, and
no writable input or register write that does it was found
(`swarm2-data-only-m1n1-minimum-20261213.md`:39-82).

### 2. External debug registers

The KTRW idea: halt a core through the external debug block and feed it
instructions. On an A9 iPad the same sequence works (KTRR:1533-1553). On the
iPhone 7, halting works and feeding instructions does not: a write to the
instruction register (`+0x084`) or the inbound data register (`+0x080`) is
refused in every state tried. On a parked core nothing executes; on a core
caught at reset the bus reports an error at `0x202210084`; on a running core
the phone died (KTRR:2798-2813). Three different requesters see the same
refusal on the core's side (`a10-debug-fabric-aliases-lane3-20261213.md`:17-25).

Stops because: no instruction transfer executes. **The cause is not
determined** (`a10-debug-inbound-20261127.md`:41-48;
`swarm3-debug-state-20261223.md`:592-602).

### 3. ROP at EL1

A chain on CPU0 reached a private page; the fetch faulted with
`ESR 0x8600000f` although the page tables allowed execution
(LEDGER:202-203, 250-272). That is the core's lock refusing the fetch. No
writer of `SCTLR` or `TTBR1` exists inside the executable range
(`a10-cpu1-saved-context-rop-20261211.md`:393-423).

### 4. The AOP

Its sleep callback runs after the reset address is locked: 23,421 reads, all
locked (LEDGER:236). Its writes to the locked SRAM word are rejected, and a
store into the protected range gives an AMCC panic
(`a10-aop-amcc-write-20261223.md`:59-65).

### 5. The PMP

Even at its earliest retained reset the reset address is already locked
(LEDGER:238, 527-542). A write to the locked AOP SRAM is rejected
(LEDGER:237).

### 6. The GPU firmware

It can write ordinary DRAM. A store into the protected range is rejected by
the AMCC, and a store to CPU0's debug block is rejected by the bus
(LEDGER:205-208).

### 7. The ISP

Studied and packaged, never run. It loses power in sleep, so it could only
prepare state (`a10-isp-foreign-requester-20261210.md`:13).

### 8. Bus firewalls

The gate on the CPU-private register space is per master port, and no software
remap of a port was found (`lane6-fabric-l2-requester-20261213.md`:16-24).

### 9. SmartIO

It can read the same registers; a write to the reset-address block gives a bus
error before lock semantics apply (LEDGER:1106-1131).

## Open ends

None of these was run, or its result was never read. They are where to start.

On the lock and reset path:
- A write to the reset-address register from the application processor with
  the lock bit clear. Only coprocessor writes were closed (LEDGER:211); one
  note gives about 10 % that an EL1 write clears it
  (`swarm2-debug-reset-adversarial-20261213.md`:48-61). Not measured.
- Whether EL1 can execute outside the range with the MMU on was never tested
  by its own probe (KTRR:385-390, 2975); the later ROP fault suggests no.
- An instruction fetch through a 32 MiB block mapping that crosses the end of
  the range (LEDGER:347-358; doubted from source,
  `a10-warm-entry-review-20261223.md`:101-113).
- An out-of-range EL1 fetch through `TTBR1`
  (`swarm3-translation-20261223.md`:29-37).
- Whether the AMCC lock drops for a moment during wake, before the application
  processor can read it (LEDGER:101-105).
- Voltage or frequency fault injection: set aside without analysis
  (LEDGER:370-372).
- The exact memory-controller field definitions
  (`swarm3-memory-decode-20261223.md`:34-40).

On external debug:
- Halting step (`EDECR.SS`) with a readback, and a breakpoint armed before
  reset (`swarm3-debug-state-20261223.md`:604-614).
- The experiments P1 to P4 and M1 and the register at `0x202f50000`
  (`a10-debug-inbound-20261127.md`:287-432).
- A demoted boot, then reset capture, as a diagnostic of whether the refusal
  is production policy
  (`lane7-historical-a10-primitives-20261213.md`:41-47).
- Which core the debug block belongs to. The latest note says it follows
  logical CPU0 (`swarm3-debug-binding-20261223.md`:18-25); earlier notes
  disagree.

On coprocessors:
- A store into the protected range from the PMP, from SmartIO, or through the
  AOP's DMA engine (`a10-aop-amcc-write-20261223.md`:10-12;
  `swarm3-iop-amcc-20261223.md`:25-47).
- Whether the AOP survives a reset of the application processor only
  (`swarm3-reset-domains-20261223.md`:98-202).
- Repointing the AOP's SRAM base or remap registers
  (`swarm3-recfg-control-20261223.md`:388-480).
- A raw-page write through the storage controller, untested
  (`swarm3-media-masters-20261223.md`:31-133).
- The whole ISP ladder.

## What does work, outside the goal

A boot through checkra1n leaves the reset address unlocked (KTRR:2979-3002),
so Linux starts on this phone from DFU mode. That needs a computer on every
boot and is not a start from iOS.

## Known wrong statements in the notes

- LEDGER:363, "`ctrr_begin = 0` skips the lock": wrong, zero makes the core
  spin (`a10-warm-entry-review-20261223.md`:122-124).
- KTRR:3199-3206, the lock may not survive sleep: measured later, it does
  (LEDGER:239).
- "No single-step, `EDECR` reads 0": only a write of zero was read back
  (`swarm3-debug-state-20261223.md`:592-602).
- The probabilities in the notes of 10 and 11 December were written before
  the device runs.
