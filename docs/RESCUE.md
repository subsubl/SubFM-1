# Backup & rescue — read before you flash anything

*Single source: this file and the hub's rescue page (`web/app/pages/rescue.vue`, Nuxt-routed since the 2026-12-24 migration — formerly `site/rescue/index.html`) carry the same content. The page text is maintained by hand alongside this file — change one, change both. Last synced: 2026-12-24.*

Flashing community firmware is at your own risk. The good news: an FM-1 that takes a bad flash is very rarely lost — but only if you follow the one community norm below.

## The number one rule: ALWAYS back up first

**Back up your unit before every flash, every time.** Your backup is the whole flash read out byte for byte; restoring it brings back your firmware, settings and presets. Without a backup, a mistake means re-installing from scratch and losing whatever was on the unit.

How to make a backup:

1. **This repo's web flasher** (`/flasher/`, Chromium-based desktop browser over HTTPS): connect the unit, *Start the tools*, then *Save a backup*. You get a `.bin` plus a `.json` with its SHA-256. Needs m-bootloader 2.2 or newer for the full MIDI-mode route (see limits below).
2. **[M-Flasher](https://github.com/jvitkauskas/m-flasher) on a computer** (desktop app): the most capable route — it reaches modes the browser cannot, and reads the flash even on units the web flasher won't help.
3. **M-UPGRADE** (M-VAVE's official tool): the stock update route. It installs firmware; it is not a backup tool — but knowing it exists matters, because a rescued unit goes back to life through an updater like it.

Keep backups somewhere safe (they contain your unit's identity data), and note the SHA-256 printed with each one.

## If the unit crashes at boot

- **The FM-1 rescues itself**: if a build crashes twice at boot, the unit goes into USB rescue by itself.
- **Force it anytime**: hold **OCT-** while switching the unit on. That is the USB rescue route: no sound, only the updater. From there you can re-install firmware with M-UPGRADE or `tools/fm1_install.py`.
- **If it still won't start** and has no m-bootloader installed: that needs [M-Flasher](https://github.com/jvitkauskas/m-flasher) on a computer, or a USB_KEY dongle. The browser flasher explicitly cannot help a stock unit that won't start (quoted limit below). This is why the backup-first norm exists.

## Known limits of the web flasher (quoted from upstream)

The embedded flasher is the [m-flasher web edition](https://github.com/jvitkauskas/m-flasher) by Julius Vitkauskas (MIT), vendored here at a pinned commit. Its upstream README documents what it will not do — we quote it rather than letting anyone rediscover it the hard way:

> - Write the boot area or the key area from a backup, or the SMK-37's Bluetooth and calibration sectors. MIDI mode can't. m-bootloader is installed only through its own package, on firmware that accepts it.
> - Send firmware's other service commands. On stock SMK-37 firmware, command `0x21` erases a sector with no protection, and the checksum doesn't cover the command byte. `lib/protocol.js` can only send what's in its `ALLOWED` list, and packages.
> - Help a stock unit that won't start. That needs M-Flasher on a computer, or the USB_KEY dongle.

And from its tested-firmware notes:

> It can't start on ChanceTheMaker's SMK firmware (`SMK-37_9NN`), whose updater only takes its own packages, nor on the older `SMK-37 Pro_900`. There, use MIDI mode or M-Flasher.

Additional practical limits, honestly stated:

- **Browser support:** Web MIDI needs a Chromium-based desktop browser (Chrome, Edge, Brave/Opera class) on Windows/macOS/Linux, served over HTTPS or `localhost`. No Firefox, no Safari, no mobile. Where the browser can't reach MIDI, use the desktop fallbacks above.
- **MIDI mode needs m-bootloader 2.2+** (hold PLAY / SEQ PLAY at power-on, choose MIDI MODE). On stock firmware the page first stores a small helper (~8 KiB) through the firmware's own update route; the unit returns to its firmware afterwards, or after 5 minutes of no activity.
- **Full backup/restore via MIDI mode** needs that m-bootloader 2.2+ route; on older setups some reads/writes are unavailable — M-Flasher on a computer covers them.

## The newer flash chip caveat (UC25HQ80)

Some FM-1 units sold recently (reportedly mostly via AliExpress, from around late 2026) carry a **UC25HQ80** flash chip (JEDEC ID `0xB36014`) instead of the original Puya P25Q80H (`0x856014`). Same 1 MiB size and plain SPI NOR commands — but firmwares that only know the old chip ID may treat these units as unknown: saves stay in RAM (lost at power-off, "flash error") and the update loader may refuse to install. Community reports:

- SLOOP issue [#238](https://github.com/isod89/sloop-fm1/issues/238) — "FM-1 with Alternate Chip - UC25HQ80 flash (0xB36014) cannot save persistently", with the accepted fix (#241) covering loader, app and USB rescue.
- GRiMMBIENT/grimm issue [#9](https://github.com/GRiMMBIENT/grimm/issues/9) — the Firmware Hub webmaster's heads-up, repasted on [the M-VAVE forum](https://forum.m-vave.com/topic/46).

What this means for you: before installing any community firmware (from anywhere, not just here), check its release notes for UC25HQ80/`0xB36014` support; on a newer unit prefer builds that accept both chip IDs. The web flasher reads and shows your unit's flash chip ID when it can, and warns when a chip has had little testing with m-bootloader. SubFM-1 apps build on SubCore, which carries the platform updates for the newer chip — check the catalog entry's `min_subcore` pin and notes before flashing.

## Installing m-bootloader (the open bootloader)

[m-bootloader](https://github.com/jvitkauskas/m-bootloader) adds hold-REC download mode, a recovery menu and MIDI mode — the routes that make backup/restore and rescuing possible from here on. It installs through the firmware's own update route (only the boot area changes); the stock bootloader can be put back with M-Flasher on a computer. Warnings the flasher itself gives, worth echoing: don't unplug during a boot-area write (an interrupted write can leave a unit needing a USB_KEY dongle), and units with the newer UC25HQ80 chip have had little testing with it. Back up first, always.

## Where to go next

- Flasher: [`/flasher/`](../flasher/) — connect → back up → install (catalog entries are SHA-256-verified before anything is written).
- Desktop fallbacks: [M-Flasher](https://github.com/jvitkauskas/m-flasher) · `tools/fm1_install.py` (in-repo, vendored from SubCore).
- Bootloader: [m-bootloader](https://github.com/jvitkauskas/m-bootloader) (spec sections 11.6/11.7 describe the commands the web flasher uses).
- Community: [thefirmwarehub.com](https://thefirmwarehub.com) — the hub that set these conventions; ask there when stuck.

*SubFM-1 is a community project, not made or endorsed by M-VAVE. "M-VAVE", "FM-1", "SMK-37" and "MKE-P37" belong to their owners.*