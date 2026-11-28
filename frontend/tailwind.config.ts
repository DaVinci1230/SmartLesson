import type { Config } from "tailwindcss";

/**
 * SmartLesson AI design tokens (institutional navy + gold).
 *
 * Colors are defined as HSL channel triples in CSS variables (see
 * globals.css) and consumed here via `hsl(var(--token) / <alpha-value>)`.
 * That indirection is what lets every utility (`bg-primary/10`,
 * `text-foreground/70`, ...) support Tailwind's opacity modifiers while the
 * actual values stay in one place, themeable without touching component
 * code.
 */
const config: Config = {
  darkMode: ["class"],
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "hsl(var(--background) / <alpha-value>)",
        foreground: "hsl(var(--foreground) / <alpha-value>)",

        surface: "hsl(var(--surface) / <alpha-value>)",
        "surface-hover": "hsl(var(--surface-hover) / <alpha-value>)",
        elevated: "hsl(var(--elevated) / <alpha-value>)",

        border: "hsl(var(--border) / <alpha-value>)",
        "border-strong": "hsl(var(--border-strong) / <alpha-value>)",

        muted: "hsl(var(--muted) / <alpha-value>)",
        "muted-foreground": "hsl(var(--muted-foreground) / <alpha-value>)",

        navy: {
          DEFAULT: "hsl(var(--navy) / <alpha-value>)",
          hover: "hsl(var(--navy-hover) / <alpha-value>)",
          foreground: "hsl(var(--navy-foreground) / <alpha-value>)",
          muted: "hsl(var(--navy-muted) / <alpha-value>)",
        },

        primary: {
          DEFAULT: "hsl(var(--primary) / <alpha-value>)",
          hover: "hsl(var(--primary-hover) / <alpha-value>)",
          foreground: "hsl(var(--primary-foreground) / <alpha-value>)",
          muted: "hsl(var(--primary-muted) / <alpha-value>)",
          // Gold is too light for small text on light backgrounds: use text-primary-strong.
          strong: "hsl(var(--primary-strong) / <alpha-value>)",
        },

        success: {
          DEFAULT: "hsl(var(--success) / <alpha-value>)",
          foreground: "hsl(var(--success-foreground) / <alpha-value>)",
        },
        danger: {
          DEFAULT: "hsl(var(--danger) / <alpha-value>)",
          foreground: "hsl(var(--danger-foreground) / <alpha-value>)",
        },
        warning: "hsl(var(--warning) / <alpha-value>)",
        overlay: "hsl(var(--overlay) / <alpha-value>)",

        ring: "hsl(var(--ring) / <alpha-value>)",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        // Bold serif for headings and brand text.
        display: ["var(--font-display)", "Georgia", "serif"],
      },
      borderRadius: {
        lg: "var(--radius)",
        xl: "calc(var(--radius) + 4px)",
        "2xl": "calc(var(--radius) + 10px)",
      },
      boxShadow: {
        glow: "0 1px 2px hsl(var(--navy) / 0.12), 0 6px 16px -8px hsl(var(--primary) / 0.55)",
        card: "0 1px 2px hsl(var(--navy) / 0.06), 0 10px 28px -16px hsl(var(--navy) / 0.22)",
      },
      keyframes: {
        "fade-in-up": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          // "none", not translateY(0): any leftover transform makes the page a
          // containing block, so position:fixed dialogs inside it would stop
          // covering the whole viewport.
          "100%": { opacity: "1", transform: "none" },
        },
      },
      animation: {
        "fade-in-up": "fade-in-up 0.4s ease-out forwards",
      },
    },
  },
  plugins: [],
};
export default config;
