/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        cream: "rgb(var(--fv-cream) / <alpha-value>)",
        ivory: "rgb(var(--fv-ivory) / <alpha-value>)",
        stone: "rgb(var(--fv-stone) / <alpha-value>)",
        charcoal: "rgb(var(--fv-charcoal) / <alpha-value>)",
        ink: "rgb(var(--fv-ink) / <alpha-value>)",
        surface: "rgb(var(--fv-surface) / <alpha-value>)",
        olive: {
          DEFAULT: "rgb(var(--fv-olive) / <alpha-value>)",
          dark: "rgb(var(--fv-olive-dark) / <alpha-value>)",
          light: "rgb(var(--fv-olive-light) / <alpha-value>)",
          soft: "rgb(var(--fv-olive-soft) / <alpha-value>)",
        },
        sand: "rgb(var(--fv-sand) / <alpha-value>)",
      },
      fontFamily: {
        serif: ['"Cormorant Garamond"', "Georgia", "serif"],
        sans: ['"Inter"', "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
