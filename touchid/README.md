# Touch ID after a start from iOS

**Experimental.** On an iPad 5 (A9, iOS 16.7.16) the lock screen unlocks with a finger that was enrolled in iOS,
without the iOS passcode and without enrolling again. This ran on one start, on 24 December 2026, with the two
drivers loaded as modules into the 7.3 C\* kernel. The service below was run by hand; its start at boot and the 7.4
kernel with the drivers built in have not run yet.

## How it works

A start from DFU boots the SEP. After a start from iOS that is not possible, and not needed:

1. iOS's shutdown leaves sepOS running, with the keys and fingerprints that iOS loaded. This is a property of leaving
   iOS through its shutdown path. From reading iOS 16, system sleep would stop sepOS.
2. sepOS keeps the message buffers iOS gave each endpoint and refuses new ones. m1n1 reads their addresses out of
   XNU at its entry, keeps the pages out of Linux's memory and lists them in `/chosen` as `apple,cstar-sep-buffers`
   (`m1n1/a9/0036`). They have to be read there: XNU sets one endpoint up only while it shuts down.
3. The SEP driver uses those buffers and sends one message, the wake from the nap iOS left sepOS in. No image, no
   ticket, no register write.
4. The sensor driver resets the sensor, closes iOS's sensor session (`0x19`), opens its own and loads a fresh sensor
   patch. No calibration is sent: sepOS has the one from iOS.
5. The driver asks sepOS which fingers it holds. A match counts only for one of them.
6. `sep-a9-inherited` lists those fingers for fprintd and tells the lock screen that Touch ID is ready.

## iOS's data

sepOS keeps an anti-replay store on iOS's disk. A wrong answer there can stop iOS from booting until it is erased and
restored, so nothing here answers:

- The store is not selected, read or written.
- If sepOS asks for it, the driver sends no answer and refuses every later request to sepOS.
- Adding, deleting and saving fingerprints is refused.
- A SEP inherited from iOS is never booted again, and never gets a store that Linux owns.

In the test sepOS did not ask. iOS started normally afterwards. Touch ID inside iOS has **not been checked** yet.

The driver has a flag to serve iOS's store (`SEP_A9_XART_RESUME`). It has never run, and nothing here uses it.

## Files

- `kernel/`: the two patches of this step, the takeover in `sep-a9` and the start on an inherited sepOS in `mesa-a9`.
  They build on 43 more (iOS's fingers shared with Linux, and a sensor that can be restarted). Complete branches:
  - [`touch-id-a9-cstar`](https://github.com/brkosebay/linux/tree/touch-id-a9-cstar): with C\*, for a start from iOS.
    The code that ran here, but as a 7.4 kernel, which has been built and not started yet.
  - [`touch-id-a9-main`](https://github.com/brkosebay/linux/tree/touch-id-a9-main): the Touch ID patches on Orchard
    main without C\*, for a start from DFU. Built, not started yet.
- `userspace/sep-a9-inherited` and its service: runs only when m1n1 passed the buffers.
- `userspace/sep-a9-fprint-sync`: writes fprintd's entries for iOS's fingers.
- `userspace/50-not-inherited.conf`: drop-in for services that boot the SEP themselves, so that they stay out.

libfprint needs the driver for `/dev/sep-bio` from
[aurora-sep-userspace](https://github.com/aurora-silicon/aurora-sep-userspace).

## Not known yet

A start from a locked iOS, suspend, and the A7 and A8.
