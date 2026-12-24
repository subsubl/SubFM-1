<!-- SPDX-License-Identifier: GPL-3.0-only -->
<template>
  <div class="px-4 sm:px-0 prose-sub">
    <p class="crumb mb-2"><NuxtLink to="/">← Back to the hub</NuxtLink></p>

    <section class="hero mt-2" aria-labelledby="rescue-title">
      <div class="hero-grid-floor" aria-hidden="true"></div>
      <div class="hero-content">
        <h1 id="rescue-title" class="display-title">Backup &amp; rescue — read before you flash anything</h1>
        <p class="max-w-[46rem]">
          Flashing community firmware is at your own risk. The good news: an FM-1 that takes a bad
          flash is very rarely lost — but only if you follow the one community norm below.
        </p>
      </div>
    </section>

    <section class="panel panel-accent mt-4" aria-labelledby="backup-title">
      <h2 id="backup-title" class="text-xl font-extrabold mb-1">The number one rule: ALWAYS back up first</h2>
      <p><strong class="text-lav">Back up your unit before every flash, every time.</strong> Your backup is the whole
        flash read out byte for byte; restoring it brings back your firmware, settings and presets.
        Without a backup, a mistake means re-installing from scratch and losing whatever was on the unit.</p>
      <p>How to make a backup:</p>
      <ol class="list-decimal pl-5 space-y-1">
        <li><strong class="text-lav">This repo’s web flasher</strong> (<NuxtLink to="/flasher/" class="text-mag hover:underline">the flasher page</NuxtLink>, Chromium-based desktop browser over HTTPS): connect the unit, <em>Start the tools</em>, then <em>Save a backup</em>. You get a <code>.bin</code> plus a <code>.json</code> with its SHA-256. Needs m-bootloader 2.2 or newer for the full MIDI-mode route (see limits below).</li>
        <li><strong class="text-lav"><a href="https://github.com/jvitkauskas/m-flasher" rel="noopener" class="text-mag hover:underline">M-Flasher on a computer</a></strong> (desktop app): the most capable route — it reaches modes the browser cannot, and reads the flash even on units the web flasher won’t help.</li>
        <li><strong class="text-lav">M-UPGRADE</strong> (M-VAVE’s official tool): the stock update route. It installs firmware; it is not a backup tool — but knowing it exists matters, because a rescued unit goes back to life through an updater like it.</li>
      </ol>
      <p>Keep backups somewhere safe (they contain your unit’s identity data), and note the SHA-256 printed with each one.</p>
    </section>

    <section class="mt-4" aria-labelledby="crash-title">
      <h2 id="crash-title" class="text-xl font-extrabold mb-1">If the unit crashes at boot</h2>
      <ul class="list-disc pl-5 space-y-1">
        <li><strong class="text-lav">The FM-1 rescues itself</strong>: if a build crashes twice at boot, the unit goes into USB rescue by itself.</li>
        <li><strong class="text-lav">Force it anytime</strong>: hold <strong class="text-lav">OCT-</strong> while switching the unit on. That is the USB rescue route: no sound, only the updater. From there you can re-install firmware with M-UPGRADE or <code>tools/fm1_install.py</code>.</li>
        <li><strong class="text-lav">If it still won’t start</strong> and has no m-bootloader installed: that needs <a href="https://github.com/jvitkauskas/m-flasher" rel="noopener" class="text-mag hover:underline">M-Flasher on a computer</a>, or a USB_KEY dongle. The browser flasher explicitly cannot help a stock unit that won’t start (quoted limit below). This is why the backup-first norm exists.</li>
      </ul>
    </section>

    <section class="mt-4" aria-labelledby="limits-title">
      <h2 id="limits-title" class="text-xl font-extrabold mb-1">Known limits of the web flasher (quoted from upstream)</h2>
      <p>The embedded flasher is the <a href="https://github.com/jvitkauskas/m-flasher" rel="noopener" class="text-mag hover:underline">m-flasher web edition</a>
        by Julius Vitkauskas (MIT), vendored here at a pinned commit
        (<a href="https://github.com/jvitkauskas/m-flasher/tree/018e3de02f7395f576a5b49f183102e045d09535" rel="noopener" class="text-mag hover:underline">018e3de</a>).
        Its upstream README documents what it will not do — we quote it rather than letting anyone rediscover it the hard way:</p>
      <blockquote>
        <ul class="list-disc pl-5 space-y-1">
          <li>Write the boot area or the key area from a backup, or the SMK-37’s Bluetooth and calibration sectors. MIDI mode can’t. m-bootloader is installed only through its own package, on firmware that accepts it.</li>
          <li>Send firmware’s other service commands. On stock SMK-37 firmware, command <code>0x21</code> erases a sector with no protection, and the checksum doesn’t cover the command byte. <code>lib/protocol.js</code> can only send what’s in its <code>ALLOWED</code> list, and packages.</li>
          <li>Help a stock unit that won’t start. That needs M-Flasher on a computer, or the USB_KEY dongle.</li>
        </ul>
      </blockquote>
      <p>And from its tested-firmware notes:</p>
      <blockquote>
        <p>It can’t start on ChanceTheMaker’s SMK firmware (<code>SMK-37_9NN</code>), whose updater only takes its own packages, nor on the older <code>SMK-37 Pro_900</code>. There, use MIDI mode or M-Flasher.</p>
      </blockquote>
      <p>Additional practical limits, honestly stated:</p>
      <ul class="list-disc pl-5 space-y-1">
        <li><strong class="text-lav">Browser support:</strong> Web MIDI needs a Chromium-based desktop browser (Chrome, Edge, Brave/Opera class) on Windows/macOS/Linux, served over HTTPS or <code>localhost</code>. No Firefox, no Safari, no mobile. Where the browser can’t reach MIDI, use the desktop fallbacks above.</li>
        <li><strong class="text-lav">MIDI mode needs m-bootloader 2.2+</strong> (hold PLAY / SEQ PLAY at power-on, choose MIDI MODE). On stock firmware the page first stores a small helper (~8 KiB) through the firmware’s own update route; the unit returns to its firmware afterwards, or after 5 minutes of no activity.</li>
        <li><strong class="text-lav">Full backup/restore via MIDI mode</strong> needs that m-bootloader 2.2+ route; on older setups some reads/writes are unavailable — M-Flasher on a computer covers them.</li>
      </ul>
    </section>

    <section class="mt-4" aria-labelledby="chip-title">
      <h2 id="chip-title" class="text-xl font-extrabold mb-1">The newer flash chip caveat (UC25HQ80)</h2>
      <p>Some FM-1 units sold recently (reportedly mostly via AliExpress, from around late 2026) carry a
        <strong class="text-lav">UC25HQ80</strong> flash chip (JEDEC ID <code>0xB36014</code>) instead of the original Puya
        P25Q80H (<code>0x856014</code>). Same 1 MiB size and plain SPI NOR commands — but firmwares that only
        know the old chip ID may treat these units as unknown: saves stay in RAM (lost at power-off,
        “flash error”) and the update loader may refuse to install. Community reports:</p>
      <ul class="list-disc pl-5 space-y-1">
        <li>SLOOP issue <a href="https://github.com/isod89/sloop-fm1/issues/238" rel="noopener" class="text-mag hover:underline">#238</a> — “FM-1 with Alternate Chip - UC25HQ80 flash (0xB36014) cannot save persistently”, with the accepted fix (#241) covering loader, app and USB rescue.</li>
        <li>GRiMMBIENT/grimm issue <a href="https://github.com/GRiMMBIENT/grimm/issues/9" rel="noopener" class="text-mag hover:underline">#9</a> — the Firmware Hub webmaster’s heads-up, repasted on <a href="https://forum.m-vave.com/topic/46" rel="noopener" class="text-mag hover:underline">the M-VAVE forum</a>.</li>
      </ul>
      <p>What this means for you: before installing any community firmware (from anywhere, not just here),
        check its release notes for UC25HQ80/<code>0xB36014</code> support; on a newer unit prefer builds that
        accept both chip IDs. The web flasher reads and shows your unit’s flash chip ID when it can, and warns
        when a chip has had little testing with m-bootloader. SubFM-1 apps build on SubCore, which carries the
        platform updates for the newer chip — check the catalog entry’s <code>min_subcore</code> pin and notes
        before flashing.</p>
    </section>

    <section class="mt-4" aria-labelledby="bootloader-title">
      <h2 id="bootloader-title" class="text-xl font-extrabold mb-1">Installing m-bootloader (the open bootloader)</h2>
      <p><a href="https://github.com/jvitkauskas/m-bootloader" rel="noopener" class="text-mag hover:underline">m-bootloader</a> adds hold-REC download mode,
        a recovery menu and MIDI mode — the routes that make backup/restore and rescuing possible from here on.
        It installs through the firmware’s own update route (only the boot area changes); the stock bootloader
        can be put back with M-Flasher on a computer. Warnings the flasher itself gives, worth echoing: don’t
        unplug during a boot-area write (an interrupted write can leave a unit needing a USB_KEY dongle), and
        units with the newer UC25HQ80 chip have had little testing with it. Back up first, always.</p>
    </section>

    <section class="panel mt-4" aria-labelledby="next-title">
      <h2 id="next-title" class="text-xl font-extrabold mb-1">Where to go next</h2>
      <ul class="list-disc pl-5 space-y-1">
        <li>Flasher: <NuxtLink to="/flasher/" class="text-mag hover:underline">the flasher page</NuxtLink> — connect → back up → install (catalog entries are SHA-256-verified before anything is written).</li>
        <li>Desktop fallbacks: <a href="https://github.com/jvitkauskas/m-flasher" rel="noopener" class="text-mag hover:underline">M-Flasher</a> · <code>tools/fm1_install.py</code> (in-repo, vendored from SubCore).</li>
        <li>Bootloader: <a href="https://github.com/jvitkauskas/m-bootloader" rel="noopener" class="text-mag hover:underline">m-bootloader</a> (spec sections 11.6/11.7 describe the commands the web flasher uses).</li>
        <li>Community: <a href="https://thefirmwarehub.com" rel="noopener" class="text-mag hover:underline">thefirmwarehub.com</a> — the hub that set these conventions; ask there when stuck.</li>
      </ul>
      <p class="note mt-2 mb-0">Source: this page mirrors <code>docs/RESCUE.md</code> (single source, kept in sync by hand).</p>
    </section>
  </div>
</template>

<script setup lang="ts">
useSeoMeta({
  title: 'Backup & rescue — SubFM-1',
  description: 'Backup-first norm, USB rescue route (hold OCT- at power-on), m-flasher web known limits, and the UC25HQ80 newer-flash-chip caveat for the M-VAVE FM-1.',
})
</script>
