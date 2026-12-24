// SPDX-License-Identifier: GPL-3.0-only
// SubFM-1 hub — ONE design system: the established Y2K/night-synth identity,
// codified as Tailwind tokens. Values are carried verbatim from the old
// site/css/site.css :root (indigo base, magenta->sun->cyan ramp, chrome bevels);
// identity was scored well — this FIXES and UNIFIES it, never replaces it.
import type { Config } from 'tailwindcss'

export default <Config>{
  content: ['./app/**/*.{vue,ts,js,md}'],
  theme: {
    extend: {
      colors: {
        // night-synth base (every text pair AA-verified in the old site's
        // contrast discipline; carried unchanged)
        ink: { DEFAULT: '#0a0918', deep: '#060512' },
        panel: { DEFAULT: '#161331' },
        line: { DEFAULT: '#322c55' },
        lav: { DEFAULT: '#edeafc', dim: '#b6b0d4' }, // 16.7:1 / 9.5:1 on --bg
        // sunset accents (sparingly: interactive + hero type only)
        mag: { DEFAULT: '#ff6ec7', ink: '#1c0616' }, // 7.8:1 / ink 7.6:1 worst stop
        cyanx: '#67e8f9', // 13.6:1 — focus rings, secondary highlights
        sun: '#fb923c', // gradient mid-stop; large/decorative use only
        peach: '#fdba74',
        okx: '#5eead4',
        badx: '#ffa1b4',
        chrome: '#cfcbe6',
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'Ubuntu', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      maxWidth: {
        shell: '62rem', // the old body max-width — samemeasurements, same calm
      },
      borderRadius: {
        hub: '10px',
      },
      backgroundImage: {
        ramp: 'linear-gradient(90deg, #ff6ec7, #fb923c 50%, #67e8f9)',
        bevel:
          'linear-gradient(155deg, rgba(207,203,230,0.62), rgba(255,110,199,0.50) 32%, rgba(251,146,60,0.40) 58%, rgba(103,232,249,0.58))',
        'sunset-btn': 'linear-gradient(100deg, #ff6ec7, #fb923c 78%, #fdba74)',
        'play-btn': 'linear-gradient(100deg, #5eead4, #34d399)',
        'chip-face': 'linear-gradient(180deg, #1c1939, #131028)',
      },
      boxShadow: {
        'glow-mag': '0 0 24px -6px rgba(255,110,199,0.45), 0 10px 38px -10px rgba(255,110,199,0.45)',
        'glow-cyan': '0 0 48px -14px rgba(103,232,249,0.30)',
        btn: 'inset 0 1px 0 rgba(255,255,255,0.45), 0 0 8px -1px rgba(255,110,199,0.55), 0 0 22px -4px rgba(255,110,199,0.45), 0 6px 30px -8px rgba(251,146,60,0.60), 0 12px 52px -14px rgba(103,232,249,0.30)',
        'btn-hover':
          'inset 0 1px 0 rgba(255,255,255,0.45), 0 0 12px 0 rgba(255,110,199,0.65), 0 0 30px -4px rgba(255,110,199,0.45), 0 8px 38px -8px rgba(251,146,60,0.70), 0 14px 64px -14px rgba(103,232,249,0.30)',
        chip: 'inset 0 1px 0 rgba(237,234,252,0.13), 0 1px 3px rgba(0,0,0,0.45)',
        panel: 'inset 0 0 0 1px rgba(207,203,230,0.10), inset 0 1px 0 rgba(237,234,252,0.08), 0 12px 32px -22px rgba(0,0,0,0.9)',
      },
      spacing: {
        horizon: '10rem', // the CONTAINED grid-floor band (see main.css)
      },
    },
  },
  plugins: [],
}
