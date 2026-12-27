/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        forest: {
          950: "#0B261B",
          900: "#123D2B",
          800: "#184E37",
          700: "#1D7547",
          600: "#268C56",
          500: "#35A96B",
          100: "#EAF5EE",
          50: "#F5F8F6",
        },
        ink: {
          900: "#18251F",
          700: "#3B4B43",
          500: "#718078",
          400: "#8C9A93",
        },
        /* AEGIS-CI dark design tokens (single source: src/styles/tokens.css) */
        ground: "#050506",
        panel: "#121218",
        raised: "#1a1a22",
        bone: "#f1eee4",
        foreground: "#e8e6e0",
        muted: "#a3a1ab",
        violet: "#8b6cff",
        acid: "#dff3b0",
      },
      boxShadow: {
        card: "0 1px 3px 0 rgba(18, 61, 43, 0.06), 0 1px 2px -1px rgba(18, 61, 43, 0.04)",
      },
    },
  },
  plugins: [],
};
