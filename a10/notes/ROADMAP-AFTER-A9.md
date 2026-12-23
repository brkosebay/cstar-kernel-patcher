## KTRR devices (A10, A11): first web research, 2026-11-20

Sources: Siguza's KTRR post (blog.siguza.net/KTRR), Project Zero's KTRW post and repo, kienhho/ktrr-notes.
- KTRR is hardware, not a monitor: (1) the memory controller (AMCC) holds a read-only physical region (start,
  end, lock) that cannot be written until reset; (2) each CPU core holds its own begin/end/lock registers: the
  range is read-only at EL1 and EL1 code must lie inside it. Both are locked early in boot; the core's part is
  set again by the reset vector on every wake. The instructions that could undo it sit in one page
  (`__LAST.__pinst`) outside the core's range (not executable) but inside the AMCC range (not writable).
- So the A9 trick (run our own EL1 code from a page of ours while a monitor tolerates us) does not carry over:
  the blocker is executing anything outside the locked range at EL1, and there is nothing to "coexist" with.
- Known way round, A11 only: KTRW (Brandon Azad, 2019). The A11 leaves the external debug registers and Apple's
  DBGWRAP enabled, so a core's reset vector can be single-stepped from another core and its KTRR setup skipped;
  that core then executes anywhere. AMCC still protects the old kernel region (irrelevant for Linux, which lives
  elsewhere). Lost when the core resets again (sleep), which fits our current no-deep-idle C* policy. Whether
  later iOS versions close the debug registers in software is unchecked.
- A10: no public generic bypass found in this search; nobody found doing an iOS→Linux jump without checkm8.
- Design consequence: one loader with a per-protection step "get one core executing our code at EL1"
  (KPP: tenant under the monitor; A11: reset-vector step via debug registers; A10: open), everything after it
  (m1n1 warm entry, iOS-left-state quiesce, Linux) shared. After that step a KTRR device needs no handshake.
