/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        forest: {
          950: "#101D32",
          900: "#14243A",
          800: "#192B46",
          700: "#263F5D",
          600: "#496884",
          500: "#8A6720",
          100: "#F5F0E3",
          50: "#F4F6FA",
        },
        ink: {
          900: "#182438",
          700: "#34445A",
          500: "#66758A",
          400: "#8693A3",
        },
        /* AEGIS-CI dark design tokens (single source: src/styles/tokens.css) */
        ground: "#F4F6FA",
        panel: "#FFFFFF",
        raised: "#F8FAFC",
        bone: "#F5F0E3",
        foreground: "#182438",
        muted: "#66758A",
        violet: "#496884",
        acid: "#E1BB62",
      },
      boxShadow: {
        card: "0 2px 8px 0 rgba(16, 29, 50, 0.045), 0 1px 2px -1px rgba(16, 29, 50, 0.06)",
      },
    },
  },
  plugins: [],
};
