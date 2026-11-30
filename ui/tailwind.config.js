/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Poiesis Phase 1 Design Tokens
        p: {
          void: "var(--p-void)",
          graphite: "var(--p-graphite)",
          steel: "var(--p-steel)",
          frame: "var(--p-frame)",
          "frame-muted": "var(--p-frame-muted)",
          text: "var(--p-text)",
          "text-secondary": "var(--p-text-secondary)",
          "text-muted": "var(--p-text-muted)",
          signal: "var(--p-signal)",
          "signal-bright": "var(--p-signal-bright)",
          "signal-ink": "var(--p-signal-ink)",
          kairo: "var(--p-kairo)",
          success: "var(--p-success)",
          warning: "var(--p-warning)",
          error: "var(--p-error)",
        },
        poiesis: {
          dark: "#080909",
          card: "#111312",
          kairo: "#0EA5E9",
          kooki: "#A78BFA",
        }
      },
      fontFamily: {
        display: ["PoiesisDisplay", "sans-serif"],
        heading: ["PoiesisDisplay", "sans-serif"],
        ui: ["Inter", "sans-serif"],
        mono: ["PoiesisTech", "monospace"],
        tech: ["PoiesisTech", "monospace"],
        sans: ["Inter", "sans-serif"],
      },
      animation: {
        'pulse-subtle': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'spin-slow': 'spin 12s linear infinite',
        'spin-reverse': 'spin-reverse 16s linear infinite',
      },
      keyframes: {
        'spin-reverse': {
          '0%': { transform: 'rotate(360deg)' },
          '100%': { transform: 'rotate(0deg)' },
        }
      }
    },
  },
  plugins: [],
}

