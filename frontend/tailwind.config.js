/**
 * Tailwind theme extension for MindTech RAG.
 *
 * Semantic color names (surface, accent) keep JSX readable and allow
 * global re-theming without hunting hex values in components.
 *
 * @type {import('tailwindcss').Config}
 */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        surface: {
          DEFAULT: "#0f1419",
          elevated: "#1a2332",
          hover: "#243044",
        },
        accent: {
          DEFAULT: "#3b82f6",
          glow: "#60a5fa",
          muted: "#1e3a5f",
        },
        border: {
          DEFAULT: "#2d3a4f",
          subtle: "#1e293b",
        },
      },
      fontFamily: {
        sans: ["DM Sans", "system-ui", "sans-serif"],
        display: ["Outfit", "system-ui", "sans-serif"],
      },
      animation: {
        "pulse-soft": "pulse-soft 2s ease-in-out infinite",
        "fade-in": "fade-in 0.3s ease-out",
      },
      keyframes: {
        "pulse-soft": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.5" },
        },
        "fade-in": {
          from: { opacity: "0", transform: "translateY(8px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      boxShadow: {
        glow: "0 0 40px -10px rgba(59, 130, 246, 0.4)",
      },
    },
  },
  plugins: [],
};
