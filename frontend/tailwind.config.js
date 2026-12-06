/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 50: "#EEF3FA", 100: "#D6E2F2", 200: "#A9C2E3", 300: "#6F97CF", 400: "#3C6DB5", 500: "#1F4F96", 600: "#143C78", 700: "#0F2F5F", 800: "#0B2447", 900: "#071833" },
        teal: { 50: "#E8F8F9", 100: "#C5EEF1", 200: "#92DCE2", 300: "#5CC7CF", 400: "#2FB1BB", 500: "#0E9AA7", 600: "#0B7F8A", 700: "#0A6670", 800: "#0A515A", 900: "#093F46" },
      },
      fontFamily: { sans: ["Inter", "system-ui", "Segoe UI", "Roboto", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(11,36,71,.06), 0 4px 16px rgba(11,36,71,.06)" },
    },
  },
  plugins: [],
};
