# A10 AOP-to-AMCC permission discriminator — 2026-12-23

Target: iPhone9,3 / D101AP / T8010, iOS 14.1 18A8395.
Owner authorized a device test after swarm-3 lane 02 completed. This document
is the durable resume point for mode 67; do not confuse it with completed mode
41 (ordinary DRAM) or mode 54 (Fender AMCC rejection).

## Current state

**CLOSED [M] for this AOP-core protected-DRAM write path.** Mode 67 was built,
installed and flown with corrected test76. Two AMCC panics match the exact
protected target PAs. Ordinary-DRAM control passed. This is not a census of
PMP, SmartIO shim, ANS or every other physical master. USB inventory
found the target phone, unlocked, reporting build 18A8395. SSH is unavailable;
this test uses Trigon in the app and does not require SSH, jailbreak or sleep.

## Change

Reuses mode 41's ordinary-DRAM different-value write/readback and exact restore
as a same-session control. Only after that succeeds does it map the live
physical word at unslid `__LAST+0x100` (`0xfffffff007770100`) into AOP's existing
temporary Normal-memory leaf. The containing 64-byte line must be zero and
inside the live AMCC protected range; CPU-range membership is deliberately
not required, because `__LAST` is outside CPU KTRR.

The AOP command-3 shell writes one distinct marker and cleans the target line.
The app reads through a fresh AP physical mapping, restores zero through AOP,
and checks the complete line. The AP never writes the protected target.
Existing AOP hook/PTE cleanup is reused; unresolved target restoration retains
the hook/mappings for reboot rather than freeing their backing.

Touched files: Trigon `a10_aop_test.{c,h}`, `exploit.c`, `ViewController.m`,
existing runner mode dispatch. Build script gained an explicit
`A10_AOP_REUSE_PAYLOADS=YES` option to compile existing embedded payloads;
the normal regeneration path references a vanished temporary SmartIO image.
No SmartIO/GFX payload change is needed for this AOP-only test.

## Outcome rules

- Distinct marker observed through fresh AP mapping and exact zero restoration:
  protected-DRAM write permission demonstrated for this AOP transaction.
- Matching AMCC panic/address: write rejected by controller.
- Unchanged memory without a matching fault: unresolved permission result;
  absence of panic is not proof of acceptance.
- Ordinary-DRAM control/setup failure: no protected-target test result.

A positive result alone is not m1n1/Linux boot. The controlled execution
transition and sustained MMU-on execution remain separate work.

## Results

### Final measured result

Both corrected-build attempts reached AMCC and were rejected. The earlier
absence of an app receipt was inconclusive; the later crash collection
resolved it. No marker acceptance or exact protected-target restore was
observed. Reboot cleared the transient AOP hook state; no more trials run.

| Flight | Boot identity | Target PA | AMCC fault address | Panic |
| --- | --- | --- | --- | --- |
| `179802832494140` | `1798025880.890376` | `0x8054a0100` | `0x054a0100` | `panic-full-2026-12-23-141910.000.ips` |
| attached `179802850000001` | `1798028341.683197` | `0x8045c4100` | `0x045c4100` | `panic-full-2026-12-23-142232.000.ips` |

Both: `AMCC_IRERRDBG_INTSTS=0x1800000`, `MCCAFERRLOG[1]=0x3f0c08`;
`MCCAFERRLOG[2]=0x58b` / `0x78b`. Panic boot epochs match the two live boot
identities and OS build is 18A8395. Panicked tasks are locationd/kernel_task;
this is an asynchronous controller interrupt, so task identity does not
identify the originating master. Exact target-address matches and attached
AOP command ordering support attribution. Neither report supplies a decoded
AMCC agent ID; do not infer one from these fields without RE.

Artifacts under
`build/kpp/a10-aop-trigon/logs/179802832494140-aop-amcc-write/crashreports/`:

- 14:19:10 panic SHA-256:
  `3bb904ffc9ee30b4b6833b42ca5c33c9306048046e249e7179624d65a51b9b00`.
- 14:22:32 panic SHA-256:
  `4d2f9b23db5a878b904a2d60fee59cbc4269a7310effe1fd976333d99c7989a8`.
- Attached host console `build/kpp/a10-amcc-test76-attached.log`, SHA-256:
  `9818c23ceb05e280a9c9a0db91f0be08279cbc7c54cac02e5eb617547a5f6813`.

### Build and flight chronology

Build passed with existing deployment-target/include-file warnings. Signed
arm64/iOS-14 binary SHA-256:
`506fff92fffe55e50bd701b8956548ca0098ff3639f723232873a3b4680bec6a`.
IPA SHA-256:
`aea9fff6a6453e5c306bcad73a75bd72e18cbd5d5df5de9531d61c80b933fd57`.
Manifest: `build/kpp/a10-aop-trigon-test75/manifest.json`.

First flight `179802826776020`, boot `1798025880.890376`: ordinary-DRAM
control PASS and exact hook/PTE cleanup PASS. Result 131 before protected
transaction: new mode-67 range check omitted the final 16 KiB AMCC page.
Live target `0x8054a0100`, rorgn `0x803370000..0x8054a3fff`, raw upper page
base `0x8054a0000`. Correct exclusive hardware end is `0x8054a4000`.
No protected write was issued. Corrected build is test76; do not treat test75
as a permission measurement.

Corrected build test76 passed and was installed. Binary SHA-256
`2ff915a2850f3ac616a06b86856d9ee20e7d2821644801df433c9e330982929d`;
IPA SHA-256
`932bd382d8d5adb825bea4c5add1a8ab25feffe5a69e91eafcbd318e53963cbd`.
Flight `179802832494140` launched mode 67, then the USB runner exited 125
after device loss/reboot. This is not yet classified as an AMCC rejection.
Collect the app's durable flight log and panic on reconnect; do not rerun.

Postcheck: phone reconnected unlocked; no launch receipt or mode-67 log for
`179802832494140` exists in Documents and the crash service returned only old
December-13 reports. Inert mode-0 launch after mounting the developer image
reports new boot `1798028341.683197` (old `1798025880.890376`), proving a reboot,
but no evidence pins it to the protected transaction. A single corrected run
with attached console capture will distinguish actual execution from the
missing-launch case; no payload/address change is planned.

Attached-console flight token `179802850000001` on boot
`1798028341.683197` reached the protected transaction. Ordinary-DRAM control
PASS; zero target line and live AMCC range passed. Exact console:

```text
AOP-AMCC target=0x8045c4100 rorgn=0x802494000..0x8045c7fff hardware=0x802494000..0x8045c8000 lock=0x1 lockdown=1
AOP-AMCC ARMED target=0x8045c4100 original=0 marker=0xa10a0067 descriptor=0x8045c4403; issuing AOP store+clean
```

Debug connection then exited 255 without a completion line. Console capture:
`build/kpp/a10-amcc-test76-attached.log`. No further trial is planned before
terminal evidence collection. This proves execution reached the intended
store, not write acceptance or an exact AMCC error class.
