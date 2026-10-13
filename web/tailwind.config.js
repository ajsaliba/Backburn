/** @type {import('tailwindcss').Config} */
// Design tokens for the viewer: a dark "operations console" palette with one accent (ember).
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: "#0a0c0f", // app background
        surface: "#101318", // panels
        raised: "#161a20", // cards on panels
        line: "rgba(255,255,255,0.07)", // hairline borders
        ink: "#e6e8eb", // primary text
        muted: "#8a93a0", // secondary text
        faint: "#5c6470", // tertiary text
        ember: "#ff6a1a", // brand / fire accent
        panel: "#101318", // legacy alias
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        float: "0 8px 24px -8px rgba(0,0,0,0.6), 0 0 0 1px rgba(255,255,255,0.06)",
      },
    },
  },
  plugins: [],
};
