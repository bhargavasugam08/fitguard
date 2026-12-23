/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        parchment: "#F4EFE6",
        card: "#FAF6EE",
        sand: "#EAE2D3",
        ink: "#141413",
        crimson: "#9E2A2B",
        slateplate: "#2B4C7E",
        gymgreen: "#2D6A4F",
      },
      boxShadow: {
        record: "4px 4px 0px #141413",
        "record-lg": "6px 6px 0px #141413",
        "record-sm": "2px 2px 0px #141413",
      },
    },
  },
  plugins: [],
};