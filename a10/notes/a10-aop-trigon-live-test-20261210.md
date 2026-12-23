# T8010 warm-jump lab: build, install and live ladder

Date: 2026-12-10. Target only: iPhone 7 (`iPhone9,3`), iOS 14.1 (`18A8395`).

This is the live companion to
`docs/kpp/experiments/a10-aop-sleep-entry-20261210.md`. It packages the exact
Trigon physical-map primitive with fail-closed AOP, PMP, GFX and ISP probes.
Launching the app is inert: no exploit or hardware write occurs until a test
button is pressed.

## Provisioning state

The paid Apple development team now contains the target phone as
`iPhone 7 A10 Linux Lab`. A dedicated one-device development profile was made
for the wildcard app ID and the installed Apple Development certificate:

- device resource: `<DEVICE-RESOURCE-ID>`, UDID `<UDID>`;
- profile resource: `<PROFILE-RESOURCE-ID>`, UUID `<PROFILE-UUID>`;
- profile expiry: 2027-12-10;
- bundle ID: `com.Alfie.Trigon`.

These IDs are not credentials. The private key remains in the macOS keychain.

## Build and install

```sh
scripts/kpp/build-a10-aop-trigon.sh
scripts/kpp/install-a10-aop-trigon.sh
```

The build is genuinely compiled and linked for iOS 14.0. Xcode 27 normally
rejects targets below iOS 15; the script changes that diagnostic to a warning
instead of compiling for iOS 15 and editing the Mach-O afterward. It also
disables chained fixups, removes unused SDK-27 storyboard resources, embeds the
one-device profile, signs with the paid development identity and verifies the
finished bundle and IPA.

Artifacts:

- `build/kpp/a10-aop-trigon/Trigon-A10-AOP.app`;
- `build/kpp/a10-aop-trigon/Trigon-A10-AOP.ipa`;
- `build/kpp/a10-aop-trigon/manifest.json`.

Xcode 27 cannot present iOS 14 as a Run destination. `ios-deploy` uses the
legacy MobileDevice path and the cached matching 14.1 DeveloperDiskImage.
There is no physical-device “run without install” mode: iOS must validate an
installed signed bundle.

On first launch, stock iOS may show **Untrusted Developer**. Open
Settings → General → Device Management (or Profiles & Device Management) →
Berkay Kosebay → Trust. This is normally a one-time step per signing identity.
iOS 14 does not have the later Developer Mode toggle.

The earlier AOP-only bundle was installed and launch-smoked on the target phone
through the matching 14.1 DeveloperDiskImage. iOS accepted this paid-team
profile without a manual trust prompt. The current 14-mode bundle is signed and
offline-verified but has not been installed or launched because the phone is
currently disconnected.

## Test order

Run only one button at a time and save the complete report shown in the app.
Every mode reruns exact target and image gates. The safe first session is:

1. **Mode 1 — AOP inventory.** Read-only. Must identify the exact live wrapper
   mapping and value `0x10e00000`.
2. **Mode 9 — PMP inventory.** Read-only. Must report either pristine state or
   a completely recognized prior armed state.
3. **Mode 13 — GFX inventory.** Read-only. It first carries the independently
   captured AOP inventory value into the AP comparison, then validates only the
   Fender firmware window and exact live firmware anchors. GFX patching remains
   hard-disabled.
4. **Mode 14 — ISP inventory.** Read-only. It reads always-on PMGR state, the
   known AOP identity and direct CPU0 IORVBAR. It never reads an off ISP/DART
   domain; every ISP control write is compiled out.

After those inventories, the focused ladders are:

- **AOP:** mode 2 proves and exactly restores the shared-DRAM hook; mode 6 then
  validates a copied live Device descriptor against the harmless wrapper word;
  mode 8 traces one deep-entry/return pair. Mode 7's ARM32 `LDRD` of IORVBAR is
  later and may be split into two bus reads. Mode 3 writes one EDITR `nop` only
  when the measured **CPU0** block is already halted at EL1, ITR-ready and
  error-free; it neither halts nor restarts a core. Modes 4 and 5 already proved
  that both AP and AOP writes to the selected locked SRAM word are blocked, so
  there is no reason to repeat them.
- **PMP:** mode 10 installs the exact 60-byte retained-resume sentinel and changes
  only Apple's pre-sleep resume-target seed after mode 9 passes; the exception
  vector stays pristine. After a shallow then deep sleep, mode 11
  distinguishes pristine, armed/unobserved, and observed state. Mode 12 always
  disarms first and requires byte-exact restoration. A rollback failure means
  keep the process alive and reboot.

Do not advance after any STOP/FAIL. The UI disables the remaining buttons for that
process. If cleanup cannot verify the original veneer/PTE values, it deliberately
keeps the exploit mapping alive and displays **keep the app open and reboot**.
Never force-quit in that state.

The runner also leaves a host-side `REBOOT-REQUIRED.txt` latch after any fatal
or incomplete launched session, so a second invocation cannot kill the
retained process accidentally. After a known-good reboot, clear it explicitly:

```sh
A10_AOP_REBOOT_CONFIRMED=YES scripts/kpp/run-a10-aop-trigon.sh clear-reboot-latch
```

The host runner installs nothing and downloads the report/result records. Safe
inventory commands are:

```sh
scripts/kpp/run-a10-aop-trigon.sh inventory
scripts/kpp/run-a10-aop-trigon.sh pmp-inventory
scripts/kpp/a10-gfx-run.sh inventory
scripts/kpp/a10-isp-run.sh inventory
```

Write modes additionally require `A10_AOP_LIVE_WRITES=YES`. The app writes
`a10-warm-lab-mode-N.log` in its Documents directory. Pull all logs manually with:

```sh
mkdir -p build/kpp/a10-aop-trigon/logs
ios-deploy --id <UDID> \
  --bundle_id com.Alfie.Trigon --download=/Documents \
  --to build/kpp/a10-aop-trigon/logs --no-wifi
```

## What this bundle intentionally does not do

It does not stage m1n1 or perform the terminal AP redirect yet. It does not
enable any GFX firmware patch or ISP/DART control write. It does not touch SEP,
syscfg, NVRAM or boot firmware. The current package measures retained execution
and requester reach so the later one-shot AP flight can be kept minimal.
