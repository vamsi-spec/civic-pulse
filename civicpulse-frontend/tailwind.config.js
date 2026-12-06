/** @type {import('tailwindcss').Config} */
// Design tokens
// - "teal" is kept as the class name so existing markup keeps working, but it now holds the BRAND scale (Port blue).
// - "navy" now holds the INK scale used for text and neutral selected states.
// Status colours (rose / amber / emerald / sky) come from Tailwind defaults and are used only for status.
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        teal: { 50: '#EEF4FB', 100: '#D7E5F5', 200: '#B0CBEC', 300: '#83ABDF', 400: '#5B8ED2', 500: '#2F6DB5', 600: '#245A98', 700: '#1D4A7E', 800: '#173B64', 900: '#10294A' },
        navy: { 50: '#EEF1F4', 100: '#DCE2E8', 600: '#3B4F63', 700: '#2E3F51', 800: '#243342', 900: '#1B2733', 950: '#121B24' },
        // greys darkened so small text reaches 4.5:1 contrast on white and light-grey backgrounds (WCAG 2.1 AA)
        slate: { 400: '#5E6B7C', 500: '#556275' },
        canvas: '#F3F5F7',
        line: '#D9DEE4',
        muted: '#5B6878',
      },
      fontFamily: {
        sans: ['"Public Sans"', '"Noto Sans Telugu"', 'system-ui', 'sans-serif'],
        serif: ['"Public Sans"', '"Noto Sans Telugu"', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'monospace'],
      },
      borderRadius: { lg: '0.375rem', xl: '0.5rem', '2xl': '0.5rem', '3xl': '0.75rem' },
      boxShadow: { card: 'none' },
    },
  },
  plugins: [],
}
