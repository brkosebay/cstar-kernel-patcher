# A11 warm-entry feasibility — 2026-12-23

Scope: assess transfer of the A10 project to A11 (iPhone 8 / 8 Plus / X).
No A11 device/build has been supplied or tested in this session. This is a
feasibility assessment, not an implemented or validated A11 port.

## Assessment

A11 is materially more promising because the missing execution-control
capability has a public demonstration: Brandon Azad's original KTRW used
working external debug to avoid per-core MMU KTRR initialization. It could
then execute new EL1 code outside the original protected physical range.
That addresses the specific execution restriction that stopped our A10
private-DRAM gateway, rather than merely adding another DRAM requester.

Sources: [Project Zero's original KTRW research](https://projectzero.google/2019/10/ktrw-journey-to-build-debuggable-iphone.html),
[KTRW repository and limitations](https://github.com/googleprojectzero/ktrw).
The original runtime bypass predates/is independent of checkm8. Current
repository instructions primarily describe a later checkra1n/pongoOS loader;
its iOS 13.3 test statement must not be used as evidence that the original
runtime bypass was tested on iOS 13.3, 14, 15 or 16. The repository shows the
older runtime path on iPhone 8 / iOS 12.1.2 and directs iOS-12 users to the
old loader. Exact target-build compatibility remains to be verified.

AMCC protection of the original XNU physical pages remains active under
KTRW. This need not block Linux code staged outside that region, provided
the new OS reserves the original protected region and does not write it.
An initial MMU-off receipt alone is insufficient: the useful A11 result is
code continuing after MMU-on with CPU KTRR not restricting it.

## What transfers from our project

- The staging layout, wired/retained allocation concepts, live ADT/boot-args
  capture, physical/virtual address discipline, cache-publication work and
  host/device receipt handling.
- Trigon's source already has an A11 branch in `Exploit/info.c`; that is a
  starting point, not validation of the finished D101-specific libkrw and
  process/thread offsets on A11.
- The warm-entry stub contract and m1n1 quiescence experience. The A10 reset
  stub/canvas script explicitly pins D101/18A8395 artifacts and must not be
  used unchanged as an A11 artifact.
- Existing Hoolock A11 CPU/SMP, USB, NVMe and device-tree support. This says
  Linux has an A11 hardware foundation, not that warm boot from iOS works.

Source: [Hoolock A11 feature matrix](https://github.com/HoolockLinux/docs/blob/master/features/A11.md).
That matrix still lists GPU as TBA; a successful boot and a complete desktop
experience are different milestones.

## Remaining work and limits

1. Verify the original debug instruction-transfer/register-state capability
   on the exact A11/iOS build, then verify the execution transition. Do not
   transfer A11 historical register behavior to every iOS build unmeasured.
2. Port device/build-specific offsets and connect the existing payload/ADT/
   boot-args preparation to a known entry state. No AOP/Fender/SmartIO chain
   is inherently required if AP debug supplies the missing capability.
3. Quiesce iOS interrupts, DMA, watchdogs and other cores while preserving the
   payload and valid DRAM/controller state. Boot is a retained handoff, not
   an ordinary full reboot through iBoot with assumed DRAM preservation.
4. First target one running CPU and a reliable m1n1/early-Linux receipt.
   Secondary bring-up and future resets need explicit handling: the stock
   reset vector still re-enables KTRR and IORVBAR remains a separate lock.
   KTRW explicitly says its bypass is lost on an ordinary core reset/sleep.
   Existing m1n1 `smp_start_cpu()` checks locked RVBAR when Apple sysregs are
   not unlocked and writes its vector only in the unlocked configuration.
   Therefore stock tethered-boot SMP behavior is not a turnkey warm path.

Local supporting source:
`build/idle/resume-sources/m1n1/src/smp.c:114` and `:286` (T8015 branch).
Current upstream counterpart:
[Hoolock m1n1 SMP code](https://github.com/HoolockLinux/m1n1/blob/idevice/src/smp.c).

The defensible conclusion is a credible hostless transition project from
already-compromised iOS, conditional on exact-build debug validation. It is
not a completed port or automatic Linux boot after a full power cycle. No
numerical success estimate is assigned.
