/** @type {import('tailwindcss').Config} */
// Palette and design tokens follow SRS §4.10 (modern SaaS dashboard look).
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#1B2A6B", // deep indigo brand colour
          50: "#eef1fb",
          100: "#d6ddf5",
          600: "#1B2A6B",
          700: "#162356",
          800: "#111b43",
        },
        gold: {
          DEFAULT: "#D4AF37", // gold accent
          600: "#bd9a2b",
        },
        status: {
          healthy: "#10b981", // emerald — healthy projects
          atrisk: "#f59e0b", // amber — at risk
          blocked: "#f43f5e", // rose — blocked
        },
      },
      fontFamily: {
        sans: ["Inter", "Roboto", "system-ui", "sans-serif"],
      },
      borderRadius: {
        card: "14px",
      },
      boxShadow: {
        card: "0 1px 3px rgba(16,24,40,0.06), 0 1px 2px rgba(16,24,40,0.04)",
      },
      transitionTimingFunction: {
        "ease-in-out": "cubic-bezier(0.4, 0, 0.2, 1)",
      },
    },
  },
  plugins: [],
};
