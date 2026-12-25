// SPDX-License-Identifier: GPL-3.0-only
// Nuxt-facing surface for the player glue: the PURE logic lives in
// web/shared/player-core.mjs (framework-free, tested under bare node --test
// by tests/test_play.mjs); this composable re-exports it for the app pages
// and adds the runtime-config-aware embed-src builder.
export {
  isAbsoluteHttpsUrl,
  pickPackageUrl,
  resolvePlayTarget,
  buildEmbedSrc,
  resolveEmuPageBase,
  playerFeatures,
  isTelemetryReadout,
} from '../../shared/player-core.mjs'
