# A10 (T8010) external debug: why + 0x080 / + 0x084 are refused

Second-opinion lane, 2026-11-27.

How this was produced: sections 2 to 4 were derived from the brief, the binaries and public
sources without reading `a10-ktrr-locked-20261126.md`. I then read its sections 15.7 to 15.14.
One measurement there (15.11 case (a): on the core parked in the pre-lock loop the write to
+ 0x084 is **accepted**) contradicted my first conclusion, which was "the path we use can never
carry the inbound registers". Sections 1, 3 and 5 below are the corrected version. Section 7
says what changed and where I disagree with the earlier document.

Evidence marks: **[bin]** verified here in a binary, the device tree or a panic log,
**[pub]** public source, **[meas]** a device measurement reported to me, **[inf]** inferred.

Names: `ED` = 0x202210000 (the debug block that answers), `HALT` = 0x202240000 (64-bit halt
register), nop = 0xd503201f.

The three states in which the instruction register has been tried **[meas]**:

| State | How cpu0 was stopped | + 0x088 before | Write to + 0x084 |
| --- | --- | --- | --- |
| **L** (loop) | parked in the pre-lock loop (`lockdown_done` = 0), then `HALT` bit 31 | 0x3053d13 | **accepted**; error bit sets (0x3053d53), nothing executes |
| **R** (reset) | `HALT` bit 29, caught before its first instruction | 0x1053d27 | bus error |
| **N** (normal) | `HALT` bit 31 on a normally running cpu0 | not recorded | bus error |

## 1. Conclusions

1. **There are two different failures, and the bus error is the less important one.**
   - The bus error (states R and N) is not a permission and not a missing register: the same
     address accepts the same write in state L. It depends on what the core was doing when it
     was stopped.
   - State L is the state the plan needs (stopped before the lock). There the write is
     accepted and the open problem is the **error bit after every instruction**.
2. **Why R and N are refused: most likely the core side of the debug unit was not live.**
   XNU's own comment says + 0x088 / + 0x084 are outside the always-powered part and fault when
   the core "is not fully powered (e.g. idling in wfi)". L is the only state where the core
   was certainly executing when stopped. Bit 25 of + 0x088 ("instructions have retired") is 1
   in L and 0 in R. A second candidate for R alone is the OS lock inside the core, which the
   core clears itself in L and which an outside write to + 0x300 may not reach. Experiment P1
   (stop a cpu0 that is kept busy) separates these.
3. **Why every instruction fails in L: not determined.** Four candidates, in my order:
   - the Hurricane/Zephyr pair: the unit hands the instruction to the physical core that is
     not the one executing (the block's affinity word never shows the performance-core bit);
   - instruction execution in debug state is fenced on production A10 silicon;
   - an enable nobody sets (+ 0x094, the 0x202f50000 tunable, a `HALT` companion bit);
   - something about the early state of the core.

   Experiments P1 to P4 and P6 each remove one.
4. **The address `ED` is the slot of a CPU this chip does not have.** Slot 2 (0x2022xxxxx) is
   cpu2 on the three-CPU A10X. On the A10 the empty slots fall through to cpu0's unit, and the
   documented windows (0x202010000, 0x202110000) are closed on production silicon as XNU says.
   This explains "differs from the device tree" and why cpu1 has no alias. It does not explain
   the refusal of + 0x084.
5. **Refused accesses are cheaper than assumed.** Every bus-error panic was raised on cpu 0,
   including a read of cpu1's block made with nothing halted. The error is latched in the L2
   controller both CPUs share and is delivered to cpu0. While cpu0 is held or parked, a refused
   access anywhere in the CPU complex window is free until cpu0 runs on. That allows a
   one-reboot sweep of the whole window, which is the way to find cpu1 (M1).
6. **Bit 27 of `HALT` is most likely the power-up request that pairs with bit 26** (the
   no-power-down request). If that is right it may be the companion that keeps the core side
   of the unit answering, which would remove the bus error in state R. It could also be a
   reset request. Section 4, experiment P4.
7. **No enable exists in iBoot, the kernel or the device tree.** The only debug register
   firmware writes is 0x202f50000 bits 18:13. The production bit (0x2102bc000 bit 0) is locked
   by 0x2102bc004 bit 31, set in SecureROM.

Confidence: 1 and 5 high, 4 high, 7 medium (two binaries examined), 2 medium, 6 low to medium,
3 open.

## 2. Facts

### 2.1 Device tree **[bin]** (`build/kc/iphone7/dt/d101.json`)

- `cpus/cpu0`: `coresight-reg` 0x202010000 size 0x40000, `reg-private` 0x202010000,
  `cpu-impl-reg` 0x202050000 size 0x1000, `acc-impl-reg` 0x202f40000. `cpus/cpu1`: 0x202110000
  and 0x202150000.
- `arm-io/pmgr` `events` names four cores: `CPU0_E`, `CPU0_P`, `CPU1_E`, `CPU1_P`.
- `arm-io/cpu-debug-interface` (sequences a DEVELOPMENT kernel runs for panic trace):
  - `cpu_halt`: 0x202f500b0 := 0xf, 64-bit. Four bits, so one per physical core.
  - `enable_trace`: 0x202f50050 := 0x8200c000; 0x202040008 := 0x5 then 0x1080003 (cpu0 only);
    0x202140008 the same (cpu1 only); 0x202f500a8 := 0; 0x202f50050 := 0xa5008000.
  - `trace_halt`: 0x202040008 and 0x202140008 := 0x1080001; 0x202f50050 := 0x80008000.
  - `light-em-up`: (0x202040000, 0x80000000, 0x80000000), (0x202040000, 0x10000000, 0x10000000),
    then the same for 0x202140000: "set halt, wait for acknowledge".
- Documented layout, per CPU slot `S` (0x202000000 cpu0, 0x202100000 cpu1): `S` + 0x10000
  debug, + 0x20000 cross-trigger, + 0x30000 performance monitor, + 0x40000 halt block (halt at
  + 0, trace control at + 8), + 0x50000 per-core block (reset address). Cluster blocks:
  0x202f2xxxx / 0x202f3xxxx clocking, 0x202f4xxxx, **0x202f50000 cluster debug**.
- `ED` / `HALT` are this layout with `S` = 0x202200000.

### 2.2 XNU **[bin]** (`third_party/xnu-8796.141.3`)

- `osfmk/arm64/cpu.c`: the debug and halt blocks are mapped only when
  `/chosen/effective-production-status-ap` is 0 ("Enable coresight debug registers on
  debug-fused chips", "Skip debug-only registers on production chips"). The performance monitor
  block is always mapped, which is the 0x202130fb0 write at each CPU start.
- `osfmk/arm64/dbgwrap.c`: on a debug-fused chip the kernel halts a core with `HALT` bit 31 and
  stuffs instructions with 32-bit writes to + 0x084 at the documented address. No wrapper, no
  companion write. On the error bit it clears memory-access mode (+ 0x088 bit 20) and writes
  + 0x090 = 4, up to 16 times.
- Two comments in that file matter here:
  - "Clear all other writable bits besides dbgHalt; none of the power-down or reset bits must
    be set."
  - "A core that is not fully powered (e.g. idling in wfi) can still be halted; the dbgwrap
    register and certain coresight registers such EDPRSR are in the always-on domain. However,
    EDSCR/EDITR are not in the always-on domain and will generate a parity abort on read."

### 2.3 Kernel 14.1 error decoder **[bin]** (AppleARM64ErrorHandler, unslid 0xfffffff0066754fc)

Format `L2C %s error%s from %s`:

| Field | Source | Our value |
| --- | --- | --- |
| kind | status bit 9 = "PIO" (a register access into the CPU complex), bit 7 = "Bus" | PIO |
| reason | info bits 17:16: 0 "addr map hole/size mis-match", 1 "bad cmd", 2 "bad size", 3 "bad mask" | 0 |
| requester | address-register bits 58:56: 0 cpu0, 1 snoop, 2 cpu1 | snoop |
| command | address-register bits 54:48 | 0x08 write, 0x10 read (no name in the table) |
| address | address-register bits 36:0 | 0x202210084 |

- "snoop": the request came from outside the two cores. Our access leaves cpu1, crosses the
  SoC bus and re-enters the CPU complex through its register port.
- Reason 0 is the catch-all. A wrong width has its own code (2), so the 32-bit width is not
  the complaint. Reason 0 is also what a unit that declines a request would produce: the text
  "addr map hole" must not be read as "the register is absent".
- The requester table has cpu0 and cpu1 entries, so both CPUs share one L2 controller and one
  set of error registers (`s3_3_c15_c8_0` status, `c9_0` address, `c10_0` info).

### 2.4 Panic logs **[bin]** (`build/kpp/iphone7/panics`)

| Log | Access | Raised on |
| --- | --- | --- |
| 104703 | read 0x202110314 (cpu1 documented block), nothing halted | cpu 0, task `bird` |
| 140138, 140815, 141531 | write 0x202210084 | cpu 0 |
| (brief) | read 0x202210000 | cpu 0 |

Every one is on cpu 0, whichever core made the access and whichever block was addressed.

### 2.5 iBoot 15.8.8 **[bin]** (`iboot.bin`, base 0x1800b0000)

- Chip-ID block 0x2102bc000: bit 0 current production mode (read at 0x1800c9e24; cleared by
  0x1800c9e34, reached from the demote thunk 0x1800c8434), bits 3:2 security domain, 6:4 board
  ID, 15:9 epoch. The measured 0x287 is production, secure, domain 1, epoch 1. Raw fuse copy at
  0x2102bc200.
- Fuse lock: **0x2102bc004 bit 31**, set by 0x1800c9f00, read by 0x1800c9ee8. Early init
  (0x1800c70c4) panics unless the lock and the ROM-disable bit (0x2102d0010 bit 0) are already
  set, so SecureROM sets the lock before iBoot. In production mode iBoot also requires
  0x2102bc004 bit 29. This lock is why writing 0x286 to 0x2102bc000 does nothing.
- No code reference to any per-CPU debug block. Code touches only the reset-address registers
  (0x202050000, 0x202150000), clocking (0x202f2xxxx, 0x202f3xxxx, 0x202f8xxxx) and 0x202f40008.
- One static tunables table (two chip-revision copies, 0x180127040 and 0x18012802c), 20-byte
  entries {register, mask, value}. It holds the three per-core writes from the brief among
  about 45 clocking and cache tunables. They are tuning values **[inf]**.
- The same table has one entry in the cluster debug block: **0x202f50000, 64-bit, mask 0x7e000,
  value 0x7c000** (bits 18:14 set, bit 13 cleared). Meaning unknown.

### 2.6 Public sources **[pub]**

- KTRW blog: "they appear only partially functional on A9 (0x202010000) and A10 (0x202210000,
  which differs from the device tree)". KTRW on A11: device-tree base + 0 and + 0x30000, 32-bit
  writes to + 0x084, 64-bit writes to the halt register, instructions run on a core caught at
  reset. Halt bits: 30 restart, 29 halt after reset, 26 "disable reset" (his guess: the
  no-power-down request). On A11 loads and stores fail in debug state.
- Bonobo JTAG configuration for T8010 (`lambdaconcept/bonobo-configs` `t8010.cfg`) and its
  OpenOCD fork (`src/target/aarch64.c`): halt through 0x202040000 / 0x202140000, 64-bit, over
  the system-memory access port; everything else through the debug access port at 0xc2010000 /
  0xc2110000. Two targets, not four. The fork knows only the halt bit. The T8010 file is
  byte-identical to the A9 one, so it is weak evidence that the A10 was exercised.
- pongoOS `src/drivers/recfg/recfg_soc.c`: A10X reset-address registers 0x202050000,
  0x202150000, **0x202250000**. Slot 2 is cpu2 on the three-CPU chip of this family.
- palera1n `-d, --demote` ("Demote effective production fuse status"), passed to checkra1n.

### 2.7 The held-core dump and the status words, decoded **[bin]**

- + 0x088 = 0x1053d27 (state R): status 0x27 reset catch, error clear, EL1, all levels 64-bit,
  non-secure, instruction register empty (bit 24), **bit 25 clear**.
- + 0x088 = 0x3053d13 (state L): status 0x13 external request, otherwise the same,
  **bit 25 set**. After a write: 0x3053d53 = error bit 6 set, no overrun (bit 28), instruction
  register empty, memory-access mode off (bit 20), transfer-full clear (bit 29).
- + 0x314 = 0x211: powered, halted, OS lock clear, double lock clear, access-disable clear.
- + 0xfb8 = 0xf: non-secure invasive and non-invasive debug enabled. The A9's 0xaf adds "secure
  debug implemented, disabled". + 0xd20 = 0x12 shows the A10 has no EL2 and no EL3, so 0xf
  versus 0xaf is the missing secure state, not a permission difference.
- + 0xfb4 = 1: lock implemented, unlocked. + 0xfa0 = 0xff: eight claim tags, none set.
  + 0xfc8 = 0x01000000: an auxiliary control register (+ 0x094) is implemented.
- + 0x020 = 2: reset catch pending. + 0x024 accepts writes and reads 0: the standard catch
  enables and single-step are not implemented here; the halt register replaces them. KTRW's
  single-stepping of the reset vector is therefore not available on this unit in any case.
- The dump starts at + 0x000, which is refused, and only the first refusal of a session is
  recorded. So it proves the non-zero registers exist and nothing about the zero ones.

## 3. Explanations

### 3.1 What the standard model allows (question 1)

- + 0x080, + 0x084, + 0x088, + 0x08c, + 0x090 share one access rule: error when the core is
  off, under the double lock, or under the OS lock. + 0x084 also ignores writes outside debug
  state, with the error bit set, or under the software lock.
- The reads exclude each of these in state R, as far as the status registers show them. No
  standard condition accepts + 0x08c and refuses + 0x084.
- Authentication inputs do not change register access in the model. They decide whether the
  core may halt, and it halts.
- After an accepted write, the error bit without the overrun bit means the instruction was
  taken and raised an exception or was rejected. A pending illegal-state flag would do that
  once, but taking that exception clears the flag, so it cannot explain a failure that repeats
  for every instruction after the error is cleared **[inf, from the published pseudocode]**.
- Two conditions the status registers cannot rule out: the OS lock as the core itself holds it
  (if the unit keeps a separate copy), and whether the part of the unit inside the core is
  clocked.

### 3.2 The bus error in states R and N

| # | Explanation | For | Against | Share |
| --- | --- | --- | --- | --- |
| X1 | The inbound registers are answered from inside the core and fault when the core is not live (not clocked, or stopped before it ran) | XNU comment **[bin]**; accepted only in L, where the core was executing; bit 25 of + 0x088 differs **[meas]** | on A11 the same write works on a core caught at reset **[pub]**; state N may have been a busy core (not recorded) | 50 % |
| X2 | OS lock inside the core still set at reset; the outside write to + 0x300 clears only the copy shown in + 0x314 | the only debug-relevant instruction the core runs between R and L is `msr oslar_el1, xzr` **[bin]**; the standard rule for a set OS lock is exactly an error response | does not explain N by itself | 25 % |
| X3 | The pair logic has not attached a physical core yet (reset) or is between cores | four physical cores, hardware migration **[bin]** | no direct evidence | 15 % |
| X4 | A static production or address gate | XNU says the blocks are debug-only | the same address accepts the write in L **[meas]** | under 10 % |

What would make it accept them: stop the core while it executes (state L already does), or, if
X1 holds and bit 27 is the power-up request, assert that bit first.

### 3.3 The error bit in state L (the real blocker)

| # | Explanation | For | Against | Share |
| --- | --- | --- | --- | --- |
| Y2 | Hurricane/Zephyr: the instruction goes to, or is only supported on, one physical core of the pair, and it was the other one that parked | the pairing is the one thing the A10 has and the working A9 and A11 lack; the affinity word (+ 0xfa8) never shows the performance-core bit, even under load **[meas]**; the parking runs were made with the cluster under load | none direct | 35 % |
| Y1 | Instruction execution in debug state is fenced on production A10 silicon | Apple's stated intent that production chips expose no debug **[bin]**; A12 closed it entirely **[pub]** | A9 and A11 production chips execute; halting, the more invasive act, is allowed | 30 % |
| Y4 | An enable that firmware never sets | + 0x094 exists **[bin]**; 0x202f50000 bits 18:13 are firmware-written **[bin]**; bit 27 and bit 26 of `HALT` are untested as companions | no software sets one on chips where it works | 20 % |
| Y3 | The early state of the core makes every instruction fault | none specific | the A9 executes in the same state **[meas]** | 15 % |

What would make it work: Y2, park the core while the cluster is on the other core type; Y1,
nothing from iOS (needs the production bit clear); Y4, the named register; Y3, a later state.

### 3.4 Apple-specific items (question 2)

- Production status: 0x2102bc000 bit 0, locked by 0x2102bc004 bit 31, set in SecureROM
  **[bin]**. No other copy found on the application-processor side.
- Firmware writes to debug hardware: only 0x202f50000 bits 18:13 = 0b111110 **[bin]**. A write
  from us would be a 64-bit read-modify-write of those bits.
- Per-core block + 0x30 / + 0x38 / + 0x2030: tuning values **[inf]**.
- `HALT`: upper 32 bits hold nothing; bit 27 holds a value **[meas]**.
- The + 0x10000 and + 0x20000 blocks of each slot are the cross-trigger unit and the
  performance monitor by XNU's numbering. Neither carries instructions.
- Slots: section 2.6 and conclusion 4.

### 3.5 Width, order, companion write (question 3)

None in XNU, KTRW or the Bonobo fork: unlock + 0xfb0, halt, clear + 0x300, 32-bit write to
+ 0x084, poll + 0x088. A real debugger uses the debug access port for + 0x084, which software
cannot reach.

## 4. Bit 27 of the halt register

Known:

- Bits 31 halt, 30 restart, 29 halt after reset, 28 acknowledge (read-only), 26 keeps the core
  from resetting (Azad's guess: the no-power-down request).
- XNU: the other writable bits are "power-down or reset bits" and must not be set.
- Bit 27 holds its value (0x38000000), so it is a level, not a trigger.
- Run 1 (walk; bit 27 set, then cleared by the next step; bit 29 kept throughout): no immediate
  effect, phone down at the restart.
- Run 2 (refused write to + 0x084 first, then bit 27): phone down at once.

Most likely **[inf]**, in order:

1. **Power-up request** (the partner of bit 26, as in the standard power control register,
   which has a power-up request and a no-power-down request). About 55 %. If so it is also
   the natural candidate for "what keeps the core side of the unit answering" (X1).
2. **Reset request held while set.** About 30 %.
3. Something else in the power or reset family. It is very unlikely to be a debug permission:
   on a debug-fused chip the kernel stuffs instructions with only bit 31 set.

Why run 2 died at once and run 1 did not: run 2 had a refused access pending for cpu0. A
pending refusal panics the moment cpu0 executes with errors unmasked. So anything that made
cpu0 run again (a reset that dropped the hold, a power cycle, or the write having omitted
bit 29) would kill run 2 and pass silently in run 1.

Reading the two unread logs:

| Log shows | Meaning |
| --- | --- |
| `L2C PIO error ... addr=0x202210084` on cpu 0 | cpu0 ran again right after the bit-27 write: the bit released or reset the core |
| `WDT timeout: CPU 0 failed to respond` | cpu0 stayed down: the bit powers it down or holds it in reset |
| no panic log, plain reboot | a reset wider than the core |
| run 1 shows anything other than the above | the walk's other bits (0 to 25, 32 to 63) are suspects too: none reads back, but a write-one trigger would not |

## 5. Experiments

Conventions: r32 / w32 / r64 / w64 = one access of that width. "nop test" = r32 `ED` + 0x088;
w32 `ED` + 0x084 = nop; r32 `ED` + 0x088. Pass = bit 24 set and bit 6 clear afterwards. After a
fail, w32 `ED` + 0x090 = 4 clears the error bit.

Rules:

- **R1.** While cpu0 is held, or parked in the loop with exceptions masked, a refused access
  inside 0x202000000 to 0x202ffffff is free until cpu0 runs on (section 2.4). Addresses outside
  that window fault on the accessing core.
- **R2.** The panic names only the first refused access of a session. Put the access you want
  judged first.
- **R3.** A read that returns non-zero was accepted; a zero is ambiguous. Presence detectors:
  + 0xff0 to + 0xffc (0x0d, 0x90, 0x05, 0xb1), + 0xfcc, + 0xfa8, + 0xfb8, + 0xd00.
- **R4.** In state L nothing is refused, so every test there is free and answers at once.
- **R5.** Log + 0x088, + 0x314, `HALT` and r64 0x202f20020 (cluster state) before every write
  to + 0x084, and sync the log before the write.
- **R6.** If a kernel call ever becomes available, the error registers can be read and cleared
  from cpu1 (the handler's clear is at unslid 0xfffffff0066755d8). That gives the refused
  address without a reboot.

### Group P: the two failures

**P1. Stop a busy cpu0 (state N, controlled).**
- Pin a spinning user thread to cpu0; tool on cpu1. w32 `ED` + 0xfb0 = 0xc5acce55;
  w64 `HALT` = 0x80000000; wait for 0x10000000; r32 `ED` + 0x314; nop test.
- Then w64 `HALT` = 0x40000000 and watch whether the phone lives.
- Results:
  - write accepted, no error bit, phone lives: instructions run on a live, fully booted core.
    The bus error is "core not live" (X1) and the state-L failure is about the early state or
    the core type. Follow with w32 + 0x084 = 0xd5130500 (`msr dbgdtrtx_el0, x0`) and read
    + 0x08c and + 0x088 bit 29.
  - write accepted, error bit: the same as L. Execution is fenced in every state (Y1 or Y2).
  - panic naming 0x202210084: refused even on a live core. X1 is wrong; X2 or X3.
- Cost: at most one reboot.

**P2. Core type at parking (Y2).**
- Park cpu0 with the cluster idle: the tool polls with sleeps instead of spinning, so the
  cluster stays in an efficiency state. Confirm with r64 0x202f20020 before and after.
  Halt, nop test.
- Repeat with the cluster forced high (a spinning thread on cpu1 before `lockdown_done` = 0).
- Pass in one and not the other is Y2, and gives the working recipe.
- Cost: none expected (state L).

**P3. Enable candidates, all in state L (free, immediate).** After each write: read back, nop
test, clear the error, restore.

| # | Write | Why |
| --- | --- | --- |
| a | w32 `ED` + 0x094 = 0xffffffff, then each bit that holds | undocumented auxiliary control, exists per + 0xfc8 |
| b | w64 `HALT` = 0x84000000 (halt + bit 26) | no-power-down request; KTRW uses the bit safely |
| c | w64 `HALT` = 0x88000000 (halt + bit 27) | only after P4 shows the bit is survivable |
| d | r64 0x202f50000 first (see M4); then flip bits 13 to 18 one at a time | the only firmware-written debug bits |
| e | w32 `ED` + 0x088 = value with bit 14 set; then bit 21; then bits 23:22 | standard control bits; also shows whether + 0x088 is writable |
| f | w32 `ED` + 0x310 = 1, 8, 9 | standard power control |
| g | w32 `ED` + 0xfa0 = 0xff (clear with + 0xfa4 = 0xff) | claim tags |
| h | w32 `ED` + 0x090 = 0xc before the nop | clears both sticky flags |
| i | instructions 0xd4a00001 (DCPS1), 0xaa0003e0 (`mov x0, x0`), 0xd5330500 (`mrs x0, dbgdtrrx_el0`) | a different class than the five already tried |
| j | w32 `ED` + 0x080 = 0x12345678, r32 + 0x080, r32 + 0x088 (bit 30) | is the data register also accepted in L |
| k | w32 `ED` + 0x400 = 0x1000, r32 + 0x400, restore 0 | is a plain core register writable in L |

**P4. Identify bit 27.** State R, no refused access before it. r32 `ED` + 0x314 twice;
w64 `HALT` = 0x28000000; r64 `HALT`; r32 + 0x314; r32 + 0x088; **nop test**; w64 `HALT` =
0x20000000; r32 + 0x314 twice; w64 `HALT` = 0x40000000.
- nop accepted with bit 27 set (no bus error after restart, or the error bit as in L): bit 27
  is the power-up request and X1 is confirmed.
- + 0x314 bit 0 drops while set: power-down request.
- + 0x314 bit 2 while set, or bits 3 and 5 afterwards (0x2bb, as after a fresh catch): reset
  request.
- If the phone dies at the 0x28000000 write with nothing pending, the bit is fatal by itself.
- Cost: one reboot likely.

**P5. OS lock inside the core (X2).** State L. w32 `ED` + 0x300 = 1; r32 + 0x314 (bit 5);
nop test; w32 + 0x300 = 0.
- Write to + 0x084 now refused (panic after release naming 0x...084): the outside lock write
  reaches the copy that gates, so X2 cannot explain state R (the lock showed clear there).
- Still accepted: the gate does not follow the outside write; X2 stays possible.
- Cost: one reboot in the first case.

**P6. Demoted boot (diagnostic only; it does not serve the untethered goal).**
- DFU, checkm8 with the demote option (`palera1n -d` / checkra1n demote, or `ipwndfu --demote`
  then boot), boot iOS 14.1, kernel read/write. Check r32 0x2102bc000 = 0x286 and
  `/chosen/effective-production-status-ap` = 0. The kernel then maps and unlocks the documented
  blocks itself: if it boots, the documented windows are open.
- r32 0x202010fb8, r32 0x202010314, r64 0x202040000. Pass: 0xf, a power status, 0.
- State L through the documented addresses (0x202040000, 0x202010084), then through `ED`.
- Results: instructions execute when demoted: Y1 (the production bit, behind the fuse lock,
  no fix from iOS). Still the error bit: not the production status; Y2 / Y4 remain.
- Cost: one DFU cycle.

### Group M: map

**M1. Whole-window presence sweep (answers question 4).** One session, cpu0 held, reads only.
- For base = 0x202000000 to 0x2027f0000 step 0x10000, then 0x202f00000 to 0x202ff0000:
  r32 base + 0xff0, + 0xff4, + 0xff8, + 0xffc, + 0xfcc, + 0xfa8, + 0xfe0, + 0xfe4, + 0xfbc,
  + 0xd00. Log every non-zero word. For every base that answers, repeat at base + 0x1000 to
  base + 0xf000.
- + 0xfcc: 0x15 debug, 0x14 cross-trigger, 0x16 performance monitor, 0x13 trace. + 0xfa8:
  0x80000000 cpu0, **0x80000001 cpu1**. Two debug blocks with one affinity would be the two
  physical cores of a CPU.
- A cpu1 debug block at base B has its halt register at B + 0x30000.
- Cost: one reboot.

**M2. Documented halt registers.** r64 0x202040000 as the first access of a session (pass:
0x30000000). In another session r64 0x202140000 first, then release (pass: no panic; cpu1's
halt register is then usable from cpu0's side). Do not halt cpu1 from cpu1.

**M3. Which registers exist.** In state R make r32 `ED` + 0x080 the first possibly refused
access, then + 0x084. Redo the 16 KiB dump from the top down.

**M4. Cluster debug block.** r64 0x202f50000 as the first access of a session, then
0x202f50050, 0x202f500a8, 0x202f500b0. Expected: bits 18:13 of the first = 0b111110. With cpu0
held, 0x202f500b0 may show which of the four physical cores is stopped.

**M5. Cluster halt path.** Only if M4 reads. cpu0 not held: w64 0x202f500b0 = 1, 2, 4, 8 in
separate sessions; watch `HALT` bit 28 and `ED` + 0x314 bit 4; if cpu0 stops, nop test; release
with w64 0x202f500b0 = 0 and w64 `HALT` = 0x40000000. This is the halt the development kernel
uses and addresses physical cores. Risk: the wrong bit stops cpu1 and the watchdog reboots.

**M6. Rest of the halt block.** r64 0x202240008 to 0x2022400f8 step 8.

**M7. Why run 1 died**, if P4 clears bit 27: repeat the walk in four sessions (bits 0 to 12,
13 to 25, 32 to 47, 48 to 63), restart after each.

### Group F: chip-ID lock

**F1.** r32 0x2102bc004 (expect bits 31 and 29), r32 0x2102bc200 (expect bit 0),
w32 0x2102bc004 = value with bit 31 clear, r32 again (expect unchanged). No fault expected.

### Order

P3 b, e to k and P2 first (state L, no reboot expected). Then P1. Then M4 and P3 a, d. Then P4
and P3 c. M1 whenever a reboot is acceptable. P6 when a DFU cycle is convenient.

## 6. Not determined

- Why every instruction sets the error bit in state L.
- Whether state N was a busy or an idle core, and + 0x088 before that write.
- Which physical core a parked cpu0 is on, and which one `ED` belongs to.
- What 0x202f50000 bits 18:13 and `ED` + 0x094 do.
- Whether + 0x080 / + 0x084 can be read, and which zero words of the dump are real.
- Whether cpu1's halt register answers at 0x202140000, and whether cpu1 has any debug block
  reachable (M1, M2).
- What bit 27 is, beyond section 4, and which bit killed run 1.
- A9 and A11 firmware: I did not fetch those images. The earlier document did (its 15.14).

## 7. Comparison with `a10-ktrr-locked-20261126.md` sections 15.7 to 15.14

What reading it changed in this report:

- Its 15.11 states that in the parked-loop case the write to + 0x084 "is accepted". My brief
  said only "is followed by the error bit". Before reading it I had concluded that the path
  through `ED` could never carry the inbound registers (a production gate, or a second address
  check on the empty-slot address). That conclusion is withdrawn: sections 1, 3 and 5 are
  built on the three-state table instead.

Where I disagree with it:

1. **15.13, "the refusal is recorded in the halted core".** It is recorded in the L2
   controller shared by both CPUs and delivered to cpu0 whichever block was addressed (log
   104703: a read of cpu1's block, nothing halted, raised on cpu 0; decoder table, 2.3).
   Consequence: probing cpu1's and the cluster's blocks is also free while cpu0 is held.
2. **15.14 part 2, "the instruction register is absent from the write map", like + 0x000.**
   Its own 15.11 case (a) shows the same address accepting the write. The refusal depends on
   the state of the core. The kernel's wording "addr map hole" is the catch-all reason code.
3. **15.12.2 / 15.14, "iBoot writes nothing in the debug blocks".** True for the per-CPU
   blocks. The tunables table does write the cluster debug block: 0x202f50000 bits 18:13.
4. **15.12.1, illegal-state flag as a remaining cause.** Taking that exception in debug state
   clears the flag, so it would fail once, not for every instruction after the error is
   cleared.
5. **End of 15.14, "this also closes the memory-access-mode idea: it needs + 0x080".**
   + 0x080 was refused on a core held at reset. In state L it has not been tried (P3 j). The
   load direction of that mode is driven by reads of + 0x08c in any case. It stays a
   diagnostic only, as that section says.
6. **15.12.4, "closed unless the instruction register can be made to work".** I would not
   close it yet: P1, P2 and P3 are free or one reboot each, and the pairing explanation (Y2)
   is untested. The affinity observation in 15.13 (performance-core bit never set) is the best
   hint for it.

Where I agree: no enable in the kernel or the device tree; the per-core tunables are not a
policy (its A9 / A11 iBoot comparison is stronger evidence than mine); 0xf versus 0xaf is the
missing secure state; without instruction execution nothing else steers the core; the reset
address is locked.
