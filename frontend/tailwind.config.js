/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-2)",
        fg: "var(--fg)",
        muted: "var(--muted)",
        border: {
          DEFAULT: "var(--border)",
          strong: "var(--border-strong)",
        },
        accent: {
          DEFAULT: "var(--accent)",
          fg: "var(--accent-fg)",
          soft: "var(--accent-soft)",
        },
        // Language identity hues (semantic, separate from the accent).
        lang: {
          en: "var(--lang-en)",
          ja: "var(--lang-ja)",
          es: "var(--lang-es)",
        },
      },
      fontFamily: {
        // Hiragino kept in the stack so Japanese renders natively.
        sans: ["Inter", "Hiragino Sans", "system-ui", "sans-serif"],
        display: ["Space Grotesk", "Inter", "system-ui", "sans-serif"],
        // Monospace for numerals, readings, and tabular data — precision cues.
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        // Consumer-app rounding: friendly but not bubbly.
        xl: "0.875rem",
        "2xl": "1.125rem",
      },
      boxShadow: {
        // A small elevation scale. Soft, warm-biased shadows that read on paper.
        sm: "0 1px 2px rgba(28, 25, 20, 0.05)",
        card: "0 1px 2px rgba(28, 25, 20, 0.04), 0 10px 26px -14px rgba(28, 25, 20, 0.14)",
        lift: "0 2px 4px rgba(28, 25, 20, 0.05), 0 18px 40px -16px rgba(28, 25, 20, 0.22)",
        pop: "0 10px 30px -8px rgba(28, 25, 20, 0.28)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "pop-in": {
          "0%": { opacity: "0", transform: "scale(0.96)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
        "grow-up": {
          "0%": { transform: "scaleY(0)" },
          "100%": { transform: "scaleY(1)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.25s ease-out",
        "pop-in": "pop-in 0.2s cubic-bezier(0.2, 0.7, 0.2, 1)",
        "grow-up": "grow-up 0.5s cubic-bezier(0.2, 0.7, 0.2, 1) both",
      },
    },
  },
  plugins: [],
};
