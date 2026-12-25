import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.tsx", "./components/**/*.tsx"],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#14323A", soft: "#4B646B" },
        slab: { DEFAULT: "#EEF2F3", line: "#D3DDDF" },
        petrol: { DEFAULT: "#0B6B72", dark: "#084F55", tint: "#DCEEEE" },
        marker: { DEFAULT: "#FFE45C", deep: "#F5CE1B" },
        alert: { DEFAULT: "#A3261B", tint: "#FBE9E7" },
      },
      fontFamily: {
        sans: ['"Public Sans Variable"', "system-ui", "sans-serif"],
        display: ['"Bricolage Grotesque Variable"', '"Public Sans Variable"', "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
