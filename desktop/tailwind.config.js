/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        amoled: "#000000",
        surface: "#0D0F13",
        surfaceElevated: "#131720",
        hairline: "#1E2430",
        cobalt: "#3B82F6",
        cobaltLight: "#93C5FD",
        mint: "#34D399",
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};
