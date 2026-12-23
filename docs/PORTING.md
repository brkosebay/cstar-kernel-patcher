# Porting to another device

The order we would follow for a new A7 to A9 device, with what to check before
going on. It is the order that worked on the iPad 5, minus the detours. Steps
marked **(not yet a tool)** were done by hand or with scripts that are not in
this repository yet.

Keep iOS bootable throughout. Every step before step 8 can be undone by a
reboot.

## Before you start

- The device starts Orchard Linux from DFU mode, with the hardware you care
  about working. This method changes how Linux is entered, not the drivers.
- A jailbreak on the installed iOS that gives kernel read, write and memory
  allocation to a root process.
- The kernelcache and the monitor image of that exact iOS build, extracted from
  your own device or its firmware file.
- A serial or USB console from m1n1. Without one you are blind.

## 1. Know your monitor

Each chip and iOS version has its own monitor build. Do not assume ours.

Find, in your monitor: what it does on an interrupt, which registers it
compares at the trapped `CPACR_EL1` write and how often, the rules of its
page-table walk, which pages it hashes, and where a reject returns.
[WATCHTOWER.md](WATCHTOWER.md) is the map of the 16.7.10 A9 monitor; its
section 9 is the list to reproduce for yours.

Check before going on: you can state the handshake instruction, the compared
registers, and the reject entry (`VBAR + 0x180` on ours) for your build.

## 2. The root table and its free slots

Read on the running iOS: `TTBR1_EL1`, `TCR_EL1`, `SCTLR_EL1`, `VBAR_EL1`, the
root table's physical address, which root slots XNU uses, and the memory
window from XNU's boot arguments.

Check: the root page is not inside a hashed segment, and there are free slots.
If the root is hashed, C\* does not work on that device.

- 16K pages (A9): 8 slots of 64 GiB; XNU uses 3.
- 4K pages (A8): 256 slots of 1 GiB; XNU uses 18. The kernel needs the 4K
  variant of the option.

## 3. Reach m1n1 from iOS, and prove the handshake there

Get from the running XNU into m1n1 with the registers of step 2 intact, and
with m1n1 keeping XNU's translation settings. Then, from m1n1's console:

1. Do the exact handshake a few times with interrupts arriving in between.
   Every one must be accepted.
2. Negative control: do it once with a wrong `VBAR_EL1`. It must be rejected.
   If it is not, you are not exercising the monitor.

Do not go on without the negative control. A run in which nothing was checked
looks the same as a pass.

## 4. Restore what the loader changed

Whatever the loader hooked or patched in XNU's protected pages must be put
back before Linux runs, and verified against the original bytes. The monitor
hashes those pages in a rotation; one full pass took about 1.27 million
handshakes on ours. Left-over patches fail after minutes, not at once.

Check: a soak of several full passes from m1n1 with no reject.

## 5. A table in a free slot

Still from m1n1: put an empty table that follows the walk rules into a free
root slot and soak through a full pass. Then repeat with one rule broken and
see it rejected.

## 6. One core to `/init`

Build the kernel with `CONFIG_ARM64_CSTAR` and boot it from RAM with a static
`/init` that uses FP. m1n1 must pass the pages to keep and place the kernel
away from them.

Check: the kernel's own verification reports no error; FP works in `/init`;
handshakes count up; the image check finds no `CPACR_EL1` access outside the
gate (in the kernel and in every module).

If the first idle never returns, the CPU idle controls differ from the cold
values. That was the case on both of our devices.

## 7. FP under load

Run a checksum tool in a loop and compare results. The monitor overwrites SIMD
registers during its checks; without saving the user FP state before the
handshake about 1 % of our runs were wrong, silently.

## 8. The second core

A core that was powered off restarts through the monitor, so keep it powered.
We take it offline in iOS the normal way, catch it before power is cut, park
it, and let m1n1 adopt it. The A7 method of @thisiscamk restarts it through a
hook in the reset path instead; which one fits depends on the chip.

Check: both cores online, handshakes on both, a two-core FP soak of several
full passes. The secondary must not touch `CPACR_EL1` during bring-up.

Keep CPU hotplug off, and deep idle states that power a core down.

## 9. Hardware, one block at a time

Compare the machine after a start from DFU with the machine after iOS:
power domains, clocks and PLLs, pins armed as interrupts, the interrupt
controller, coprocessors still running **(not yet a tool beyond power
domains)**. Fix each difference in m1n1's warm entry so the driver sees a
cold-boot machine. Patch a driver only when m1n1 cannot produce that state.

Order that worked: console and USB, storage, then the rest. What we found on
the A9 is in [METHOD.md](METHOD.md), "Hardware after iOS".

## 10. Without a computer

Load the kernel from the boot entry on the device, have m1n1 start it without
a host, and start the loader from an app. Add the checks that matter when
there is no way back to iOS: device and build identity, payload hashes, an
attempt lock, battery level.

## Failure signs we met

| Sign | Usual cause |
|---|---|
| Rejects only after minutes | patched XNU pages not restored (step 4) |
| A reject on the second handshake of a run | a compared register differs; the compare runs on about 1 handshake in 8 |
| Every later handshake refused | the violation flag is sticky; find the first reject |
| Hang inside the `msr` | a reject entered the vector page at the saved `VBAR`, and nothing valid is mapped there |
| Wrong checksums, no fault | user FP state not saved before the handshake (step 7) |
| Freeze at the first idle | idle controls not at the cold values (step 6) |
| One core spinning in an interrupt | a pin iOS left armed with no driver for it |

## Mistakes we made

- Wrote the handshake with another source register. Only the exact instruction
  is accepted.
- Read `CPACR_EL1` while the trap was armed. A read counts as an access.
- Restored the patched places at a fixed address after the kernel had been
  relocated.
- Trusted a short clean run. The checks rotate; only full passes count.
