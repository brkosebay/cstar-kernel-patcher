# Swarm 3 Lane 03 — A10 physical-core pairing, debug binding and busy-core provenance

Date: 2026-12-23. Target: iPhone 9,3 / D101AP / T8010 (A10), iOS 14.1
18A8395. Scope: physical-core/debug binding and provenance only. No device,
source, build, ledger or shared-server changes. Kernelcache identity confirmed
read-only in shared Ghidra `:8784`: SHA-256
`ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`, image base
`fffffff00564c000`.

Marks: **[M]** device measurement, raw receipt re-read here; **[M-doc]** device
measurement recorded in the old study, no independent raw file found;
**[B14]** exact 18A8395 kernel static; **[DT]** exact `d101.json` / live ADT
dump; **[S]** newer supporting source (not identical binary); **[pub]** public
architecture; **[I]** inference; **[U]** unknown.

## Result

**Bounded negative.** No physical-core binding candidate survives the existing
evidence as a warm-entry route. The retail block at `0x202210000` is associated
with **logical CPU0's currently active physical core**, not with a dead
partner core or CPU1: its power/running/halt status follows CPU0 in both the
efficiency and performance states, its DBGWRAP halt at `0x202240000` stops
CPU0, and CPU0's outbound `dbgdtrtx_el0` marker appears at `+0x08c` while the
cluster is in performance state. `EDDEVAFF0 = 0x80000000` is a static logical
affinity word, not evidence that the block is bound to an inactive E-core.

The busy-core conflict is also resolvable from raw receipts: a normal-running
CPU0 was halted and a `+0x084` write was refused by L2C, recorded in
`panic-full-2026-11-27-140815.000.ips` (task `routined`, CPU0 user context).
Saying the normal-core test was "never flown" is wrong. What is missing is
only the *new* `a10-krw halt-live`/`p1` tool's log; those commands did not exist
in the 2026-11-27 `a10-krw.next` binary. A controlled pinned-spinner version
with recorded pre-state would be confirmatory, not a new route.

One narrow binding question remains unmeasured: whether ED0's **outbound DTR
marker path** also tracks CPU0 while the cluster is in a recorded efficiency
state (pstate 1–3), as its halt/power status already does. A small read-first
discriminator is specified below. Even a positive result only closes the
pairing explanation; it does not provide an instruction-transfer or KTRR
bypass.

## 1. Exact artifacts and static evidence

### 1.1 Device tree: documented topology is per logical CPU

Exact DT `build/kc/iphone7/dt/d101.json` (SHA-256
`c8316317b47550789b7be08e4d7015e81933595728554b2b624487874036f8b2`), text
`build/adt-dl-t8010/d101.txt` (SHA-256 `72a18ce61856951dc7d3c5fe2d3cf5242817f15ce121735075fd73cc1ac12568`):

- `/cpus/cpu0` and `/cpus/cpu1` are both `apple,hurricane-zephyr`; `reg` 0/1,
  `cpu-id` 0/1.
- `reg-private` and `coresight-reg`: `0x202010000` (cpu0) / `0x202110000`
  (cpu1), size `0x40000`. Each logical CPU owns one four-region CoreSight
  window: +0 ED, +0x10000 CTI, +0x20000 PMU, +0x30000 Apple halt/UTT.
- `cpu-impl-reg`: `0x202050000` / `0x202150000`; reset-address block is
  `0x202050000` / `0x202150000` (confirmed locked, bit 0 set, in 15.13).
- `acc-impl-reg`: shared `0x202f40000`.
- `/arm-io/pmgr/events` names four physical-core events: `CPU0_E`, `CPU0_P`,
  `CPU1_E`, `CPU1_P`; the separate E/P VVFC tables and shared cluster p-state
  register `0x202f20020` are documented in the old study. `cpu-debug-interface`
  has no 0x2022 address.
- `/arm-io/cpu-debug-interface` commands decode through XNU's
  `pe_init_debug_command` format:
  - `cpu_halt`: map `0x2f50000` (+ `gSocPhys`) size `0x1000`, then write 64-bit
    `0xf` to offset `0xb0` (physical `0x202f500b0`). It is a **physical-core
    halt bitmap**, not a selector.
  - `enable_trace` / `enable_alt_trace`: cluster `+0x50`, `+0xa8`, and per
    logical CPU `0x202040008` / `0x202140008`.
  - `trace_halt`: per logical CPU `0x202040008` / `0x202140008` and cluster
    `+0x50`.
  - `light-em-up`: per logical CPU halt registers `0x202040000` /
    `0x202140000` (32-bit pulse sequence).

### 1.2 Exact 18A8395 kernel: debug map and CPU selection are logical

- `FUN_fffffff007272694` = `configure_coresight_registers` exact decompile:
  - input `cpu_data` fields (32-bit-indexed `ushort *` arithmetic in Ghidra):
    `+0x1a8` ED virtual mapping, `+0x1b8` PMU mapping, `+0x1c0` UTT/halt
    mapping, `+0x1c8` physical base from DT `reg-private`; per-CPU topology
    `coresight_regs` at topology `cpus[cpu_number] + 0x58`.
  - It maps the whole `coresight-reg` window per logical CPU. On retail
    (`DAT_fffffff007814a18 == 0`; source `coresight_debug_enabled = FALSE`),
    it **skips mapping/unlocking ED (+0) and UTT (+0x30000)** and only unlocks
    the PMU sub-block at base + 0x20000: `0x202030fb0` / `0x202130fb0` =
    `0xc5acce55`. This matches the DT layout and the measured live PMU unlock
    at `0x202130fb4 = 0x1` (15.9).
  - The exact code has no physical-core/MPIDR argument; only `cpu_number`.
- `FUN_fffffff00727c40c` exact: the Hurricane error handler reads
  `MPIDR_EL1` (`0xfffffff00727c418`), extracts bit 16 (`ubfx w8,w8,#0x10,#0x1`
  at `0xfffffff00727c438`) for the `p-core?%d` field, and reads Apple
  migration-status sysreg `sreg(0x3,0x4,c0xf,c0x0,0x4)` (documented as
  `S3_4_C15_C0_4`), then panics. It does not use either value to choose a
  debug base. Offset `+0xd20 = 0x12` and other ID words are feature IDs; the
  MIDR at `+0xd00 = 0x611f0061` (Apple implementer `0x61`, variant 1, part
  `0x006`, rev 1) is the single shared T8010 Hurricane-Zephyr part number
  (`m1n1` `MIDR_PART_T8010_2_HURRICANE = 0x6`).
- Newer XNU 8796 source **[S]** confirms the model: `ml_dbgwrap_halt_cpu`
  takes a logical `cpu_index`, uses `cpu_datap(cpu_index)->
  coresight_base[CORESIGHT_UTT] + 0`, and never reads MPIDR. `MPIDR_PNE_SHIFT
  16 // pcore not ecore` is used for core-type-specific SPR selection/printing,
  not to index CoreSight blocks. `PER-CPU coresight-reg` is parsed in
  `machine_routines.c` keyed by CPU node.
- Error decoder exact: `FUN_fffffff0066755a8` / `FUN_fffffff0066754fc`
  (`AppleARM64ErrorHandler`) formats `L2C PIO error ... addr=... cmd=...` from
  L2C status/address/info; requester bits decode coarse `snoop`, not a specific
  external master.

### 1.3 Arm definitions used

- `+0xd00` = MIDR_EL1 alias; `+0xfa8` = EDDEVAFF0, commonly MPIDR[31:0];
  `+0xfac` = EDDEVAFF1 = 0 in the raw dump.
- `EDSCR = +0x088`; `EDPRSR = +0x314`; `EDRCR = +0x090`;
  `EDITR = +0x084`; `EDLAR = +0xfb0`; `EDLSR = +0xfb4`;
  `EDDEVAFF0 = +0xfa8`; `EDDEVAFF1 = +0xfac`; `EDPFR = +0xd20`;
  `EDDFR = +0xd28`; `EDDEVARCH = +0xfbc`; `EDDEVTYPE = +0xfcc`;
  CoreSight CIDR `+0xff0..: 0x0d,0x90,0x05,0xb1`.

## 2. Documented CoreSight vs retail aliases

All **[M]** receipts are duplicate-deduplicated across `build/kpp/**`:

- Documented CPU0 ED sub-block `0x202010000` is a **decode hole** even while
  CPU0 runs: raw panic `panic-full-2026-11-27-124503.000.ips` (12:45:03,
  task `backboardd`) records `L2C PIO ... addr=0x20201008c cmd=0x10` (read).
- Documented CPU1 ED sub-block `0x202110000` is a hole while CPU1 runs:
  `panic-full-2026-11-27-104703.000.ips` (`addr=0x202110314` read, task
  `bird`); `panic-full-2026-11-27-120628.000.ips` (`addr=0x20211008c` read,
  task `a10-krw`).
- Other candidate sibling windows also faulted: `0x202290008c`,
  `0x202250008c`, `0x202a1008c`, `0x202c1008c` (raw panics at 12:16, 12:26,
  12:28, 12:40 on 2026-11-27).[M]
- The only answering block is `ED0 = 0x202210000` with wrapper
  `H0 = 0x202240000`. `0x202310000` and `0x202410000` are address aliases of
  the same unit: same DTR/sticky state, `0x202340000` halt stops CPU0, marker
  written from CPU1 never appears; probe at `0x202210000 + 0x000` panics
  (`panic-full-2026-11-27-143221.000.ips`). Aliases cannot select another
  physical core.
- `a10-ed0.bin` (SHA-256
  `caba64d9e12ec2781141e1fddfedb5ead8bfba32ebdd4be6200f19a03cfb6fd6`,
  16 KiB full dump taken 2026-11-27 15:47 while CPU0 was held in reset catch)
  has only first-page content: `+0x020=2`, `+0x088=0x1053d27` (reset-catch
  status 0x27), `+0x314=0x211` (powered/halted), `+0xd00=0x611f0061`,
  `+0xd20=0x00000012`, `+0xd28=0x10305f06`, `+0xd30=0x10011120`,
  `+0xd38=0xf0100001`, `+0xd58=0x00111000`, `+0xfa0=0xff`,
  `+0xfa8=0x80000000`, `+0xfb4=1`, `+0xfb8=0xf`, `+0xfbc=0x09106a15`,
  `+0xfc4=2`, `+0xfc8=0x01000000`, `+0xfcc=0x15`, CIDR `+0xff0..`.
  `+0x080`/`+0x084` are refused (L2C PIO), as 15.13 records.

## 3. What the answering block actually belongs to

### 3.1 It follows logical CPU0 across both core types

- **Efficiency state:** raw log
  `build/kpp/a10-el1-editr/logs/selector-20261212T094625Z/a10-ops.log` lines
  48–55: `lab start, forced cluster state 1`; cluster register at arming and
  halt `0x610f8c01` (pstate 1); CPU0 parked and halted via H0; halt status
  `EDPRSR=0x211`, `EDSCR` before probes `0x3053d13` (external debug request).
  Thus the block reported powered+halted for the logical CPU0 core executing
  in efficiency state.
- **Performance state:** with both cores busy, cluster pstate read
  `0x610f9c09` (15.9 [M-doc]); `0x202210000+0x314` read `0x20b` (powered) and
  `+0x088` read `0x2013c02` (status 0x02 running). A block tied to a
  power-gated E-core could not report powered/running; this is the active
  P-core of logical CPU0.
- **Outbound DTR is logical CPU0:** `whoami` marker test (15.9 [M-doc];
  command and format string are present in the 2026-11-27 binary
  `build/kpp/iphone7/a10-krw.next`, SHA-256 `a267733d...`, so the test path
  existed that day): writing `msr dbgdtrtx_el0` from CPU0 caused the marker to
  appear at `ED0+0x08c`; writes from CPU1 did not; at busy pstate 9, marker
  hits were seen in `0x202210000` and `0x202410000` identically and never when
  the thread was on CPU1. No raw file from that November day survives, so
  this particular claim is **[M-doc]**, not a re-read raw receipt.
- **Halt/restart/reset state tracks CPU0:** H0 bit 31 gives ack and
  `EDSCR=0x3053d13`/`EDPRSR=0x211`; bit 30 restarts to `0x3053c02`; bit 29
  produces reset catch `0x1053d27`; CWRR produces `0x1053d27`/`EDPRSR=0x219`
  (mode 64 log SHA-256 `5ba62e12...`). The 15.13 block ID and status are
  consistent with a normal v8.0 external-debug unit, not a disconnected
  slave.

### 3.2 What the affinity word does and does not show

`EDDEVAFF0 = 0x80000000` (`+0xfa8`, bit 16 clear). XNU calls bit 16
`MPIDR_PNE` ("pcore not ecore"), and exact 18A8395 `FUN_fffffff00727c40c`
prints MPIDR bit 16 as `p-core?`. However:

- The value is immutable in the held reset-catch dump and also reported at
  busy pstate 9 (`+0xfa8=0x80000000`, `+0xd00=0x611f0061`, "affinity word does
  not follow load", 15.13 addendum [M]).
- Yet ED0 is powered/running at pstate 9 and sees CPU0's DTR marker there.
  Therefore `EDDEVAFF0=0x80000000` cannot mean "this block belongs to the
  inactive E-core". It is a static logical-slot affinity value (or a field
  that does not track migration), and using it to infer E/P ownership is
  unsound. The `MIDR` part number is shared by both fused cores, so it also
  cannot identify core type.

### 3.3 DBGWRAP logical vs physical selection

Exact kernel and newer source agree: `ml_dbgwrap_halt_cpu(int cpu_index)`
addresses `cpu_datap(cpu_index)->coresight_base[CORESIGHT_UTT] + 0` and writes
bit 31. On T8010 that is the per-logical-CPU UTT at base + 0x30000
(`0x202240000` alias for CPU0); it has no MPIDR/physical-core select. The
`0x202240000`/`0x202340000` writes stop CPU0, not a chosen one of CPU0_E/P.
The old Stage-A plan's "0x202310000 is cpu1" was corrected in 15.9; 0x2023 is
just an alias of the same CPU0 unit.

### 3.4 Cluster halt map correction

The old Lane-3 C2/M4 prediction that reading `0x202f5000b0` while CPU0 is held
would report which physical core stopped is **contradicted by raw flight
data**:

- In `selector-rop-hold` (raw tail
  `build/kpp/a10-el1-editr/logs/corrected-order-20261212T111842Z/a10-ops-tail.log`,
  SHA-256 `a3d744c1...`), CPU0 was in state L with `EDPRSR=0x211` and halted
  by H0; the tool read `cluster+0xb0` as 0 before any cluster write.
  Therefore `+0xb0` is not a mirror of the UTT/H0 halt state.
- Writing 64-bit `1` to `+0xb0` latched readback `1`; restoring with `0` in
  the same terminal state did not clear it (`restored=0`); a 32-bit write did
  not latch. Mode 49 receipt
  `179708060431539-.../a10-warm-lab-mode-49-...log` SHA-256 `f15217af...`
  records `selector_receipt=0x1 selector_after=0x1` and
  `EDSCR 0x3053d13->0x3053d53` (ERR), i.e. the NOP still refused.
- `+0xb0` is the DT `cpu_halt` **write-latched physical-core halt bitmap**
  (default all-core value `0xf`), not a mux selecting which core the ED block
  addresses. Which bit maps to `CPU0_E/P` vs `CPU1_E/P` is unmeasured; writing
  a wrong bit while CPU1 runs would stop the tool/watchdog. It is not an
  entry candidate.

## 4. Busy-core / normal-core conflict, reconciled from raw receipts

The December 14 ledger and Lane 3 said the busy/normal-core test was never
flown, citing the missing `cmd_halt_live` receipt. That is incorrect as
stated, although the exact modern tool command was indeed never run:

1. **Raw normal-context refusal exists.** `panic-full-2026-11-27-140815.000.ips`
   (SHA-256 `875e5c39...`, 14:08:15) records:
   `panic(cpu 0): "L2C PIO error ... addr=0x202210084 cmd=0x8(UNKNOWN) ... INF=0x2103"`,
   panicked task `pid 1356: routined`, thread `tid 10037`, dispatch queue
   `NSPersistentStoreCoordinator 0x13de4be40`, `FAR=0x13df5f570`, user frames.
   CPU0 was executing a normal userspace daemon when the deferred refusal was
   delivered. A reset-idle catch cannot produce task `routined` (compare
   `140138` and `141531`, 14:01/14:15, whose panicked thread is
   `kernel_task tid 102 idle #0`).
   `panic-full-2026-11-27-161154.000.ips` (SHA-256 `1da165b7...`, 16:11:54,
   task `a10-krw` pid 969 with two runnable threads, CPU0 user context
   `FAR=0x1085d0000`) is a second normal-user-context receipt at the same
   address. `panic-base-2026-11-27-151637.ips` / `154530.ips` (same address,
   panic on CPU1) show the refusal path also when CPU0 is held; they do not
   change the normal-core conclusion.
2. **15.13's old prose is therefore substantiated.** Raw receipts at
   `140138/141531` (state L/R idle), `140815` (normal userspace),
   `142550`/`145108` (64-bit `+0x080` writes `INF=0x2107`/`0x2103`),
   `143221` (`+0x000` read) match 15.13's stated sequence. The earlier
   reviewer's bounded search missed these `.ips` JSON strings, not the events.
3. **Tool-version provenance explains the missing `cmd_halt_live` log.** The
   Nov 27 13:32 binary `build/kpp/iphone7/a10-krw.next` (SHA-256
   `a267733d...`) contains `whoami` but no `halt-live` or `p1` strings. Current
   `build/kpp/iphone7/a10-krw` (SHA-256 `c34c9a1a...`, Dec 10) and
   `tools/ios-kpp-probe/a10-krw.m` contain `cmd_halt_live` and `cmd_p1`.
   Absence of `cmd_halt_live` logs is therefore not evidence that no
   normal-core measurement occurred.
4. **What remains genuinely open:** a controlled pinned-spinner test with
   recorded cluster pstate, marker proof of which thread was on CPU0, and
   EDSCR/EDPRSR before the write. The raw `140815`/`161154` receipts show
   normal userspace execution but do not record pstate or a formal pin; and a
   normally running core refuses `+0x084` at L2C before core-side EDSCR.ERR,
   the same failure class as state R, not the state-L accepted-but-ERR
   signature. That is worth knowing only diagnostically; it is not a fresh
   high-value discriminator and current `cmd_halt_live` itself does not pin a
   spinner (it waits for the main thread to be on CPU1 with CPU0 powered).

## 5. One still-unmeasured binding question and read-first discriminator

**Question.** Does ED0's outbound DTR register path (`+0x08c`, marker written
by `msr dbgdtrtx_el0` from CPU0 userspace) also track logical CPU0 while the
cluster is in a recorded **efficiency** state (pstate 1–3), as its
halt/power/status path already does in the `lab` pstate-1 receipt and its
status/DTR path does in performance state? This is distinct from alias scanning
and does not write any debug block or cluster debug register.

**Read-first discriminator specification (no code/device action here):**
1. On the already-proven two-thread user harness, read cluster pstate register
   `0x202f20020` (bits 4:0) before and after each sampling window; record its
   complete 64-bit value. Do not touch any ED/UTT/cluster halt register.
2. First prefer passive sampling: run 400 `whoami`-style rounds with each
   round writing a unique `msr dbgdtrtx_el0` marker and immediately reading
   `ED0+0x08c`. Correlate rounds where pstate is in 1–3. If pstate never enters
   1–3 while CPU0 is scheduled, optionally use the already-proven lab pstate
   write to `0x202f20020` low bits 1–3 (with record and restoration), as in the
   2026-12-12 `lab` receipt.
3. In the same window, when `ED0+0x314` bit 0 is 1 (powered) and EDSCR status
   field reads 0x02 (running), record `ED0+0x088`, `ED0+0x314`, `ED0+0xfa8`,
   `ED0+0xd00`; verify whether CPU0's marker is observed in `ED0+0x08c` while
   pstate is 1–3. No halt, no EDITR write, no new address.
4. Interpretation: pass (same marker/powered-running status at pstate 1–3 as
   at pstate 9) makes ED0 a logical-CPU0 debug interface across both fused
   core types and closes the pairing hypothesis for the status/data paths.
   Failure (marker disappears or ED0 loses powered/running while CPU0 runs in
   efficiency state) would identify a core-type-specific path and require
   revisiting binding, but still does not by itself provide an instruction
   write or a KTRR-clear entry. Inbound EDITR symmetry cannot be tested
   without an admitted instruction write, which is exactly what is missing.

## 6. Complete-chain constraint for any debug/instruction edge

Any hypothetical fix to binding that made EDITR execute must still land at
**pre-lock** control flow for a Linux MMU-on route:

- Exact reset vector `0xfffffff007138400`: `lockdown_done` is read once at
  `0x...8430`/`...8438` (zero self-loops at `0x...8438`). Bounds are read from
  locked cells `0xfffffff0070e3b20`/`28`; KTRR lower/upper/lock are written at
  `0x...845c`/`...8460`/`...8468` before the two accepted handlers are
  consulted at `0x...84b0`/`...84b8`. State L is caught in the cached-zero
  loop; reset-catch state R/CWRR stops at `0x...8400` before the lock writes.
- If an instruction transfer worked in state L or R/CWRR, a single injected
  `msr dlr_el0, x0` (after loading m1n1 physical entry) plus restart would
  redirect the core to m1n1 **without executing the KTRR lock writes on that
  core**. The core's KTRR lock remains clear; when m1n1/Linux enables MMU and
  executes from ordinary DRAM outside the XNU AMCC protected range, its fetches
  are not blocked by KTRR. The AMCC range (`[0x802dd4000, 0x804f04000]`,
  mode 63) protects XNU text globally, not arbitrary Linux DRAM; CPU1/XNU
  still needs stopping or parking, which this lane does not supply.
- Conversely, a state-N (already-locked core) EDITR success only permits
  turning the MMU off and redirecting to an MMU-off entry. The per-core KTRR
  lock remains set; re-enabling the MMU with Linux code outside the locked
  executable range produces ESR `0x8600000f` (measured on private DRAM). The
  lock is not cleared by `msr sctlr_el1` and the protected range/lock cells
  remain AMCC-protected; mode 63 found no writable boundary page. MMU-off m1n1
  entry is therefore not a Linux capability. Any complete chain must either
  redirect/neutralize KTRR before `0x...845c`, or obtain a new admitted writer
  to the protected lock/range cells (outside this lane; known CPU/Fender/SmartIO
  routes are closed).

## 7. Explicit uncertainty / contradictions

- `ED0` tracing the active core across pstate 1 (halt/status) and pstate 9
  (powered/running status + DTR marker) is strong but the DTR marker at
  pstate 9 is a prose-only [M-doc] record without a saved raw log; one raw
  pstate-1 halt receipt exists. The proposed DTR check in efficiency state is
  the one narrow missing read.
- `EDDEVAFF0` bit 16 is clear (`0x80000000`) at both reset and pstate 9.
  Whether Apple's A10 DEVAFF0 is fixed logical affinity or a stale field is
  [U]; it cannot be used as positive proof of an E-core-bound block. The exact
  kernel's `p-core?` label shows the header/software convention, not a
  hardware migration observation from iOS.
- The exact physical meaning of `cluster+0xb0` bit numbering is [U]; only the
  all-cores DT value `0xf`, raw zero read under H0 halt, and sticky bit-0 write
  were measured.
- No per-core `MPIDR_EL1` was read from a halted A10 core (EDITR refused);
  therefore the executing core's bit-16 value is inferred from exact kernel
  labeling plus pstate semantics, not directly measured.
- The 2026-11-27 normal-context panics show refusal but not a formal pstate or
  pin; the new `cmd_halt_live`/`p1` paths have no device receipts.

## Result for orchestrator

Lane 03 returns **no promoted candidate** (bounded negative). Physical-core
pairing is not supported as the reason for A10 EDITR refusal: the only
answering block is a logical-CPU0 proxy that reports powered/running/halted
with CPU0 across efficiency and performance states, receives CPU0's outbound
DTR marker at pstate 9, shares a single MIDR part for both cores, and its
`0xfa8` affinity is static. The `0x2022/3/4` family is one aliased CPU0 unit;
documented 0x2020/0x2021 ED windows are L2C holes; `cluster+0xb0` is a sticky
halt bitmap, not a selector. The normal-running-core refusal was measured
(raw `panic-full-2026-11-27-140815.000.ips`, task `routined`, plus later
a10-krw-context receipts); the missing `cmd_halt_live` strings are explained by
the older Nov 27 binary lacking that command. The only still-unmeasured narrow
binding check is ED0's outbound DTR tracking in a recorded efficiency state
(spec above), which is diagnostic only. Even a hypothetical binding/EDITR win
must redirect before the reset-vector KTRR lock writes (`0x…845c–468`) to
reach Linux with MMU on; state-N MMU-off m1n1 entry does not neutralize KTRR.
