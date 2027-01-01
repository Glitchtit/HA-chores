/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      screens: { lg: '900px' }, // two columns and the side menu; Home Assistant's own sidebar takes 256px of a laptop
      colors: {
        // Night plum, from the cabin after dark. 900 is the page, 800 a raised surface.
        gray: {
          100: '#fff1e3', 200: '#f3ddd0', 300: '#e6c9bc', 400: '#d3a99c', 500: '#b58c80',
          600: '#6b4350', 700: '#472a36', 800: '#3a222d', 900: '#24151d', 950: '#190d14',
        },
        ember: { DEFAULT: '#ff8b3d', dark: '#c95a1c', ink: '#35130a' }, // the one main action
        candle: '#ffd27a', // what is selected, and what you earn
        ice: '#8fd6fb',    // other people
        gill: '#f99ab8',
        late: '#ff9d80',
      },
      fontFamily: {
        sans: ['Gabarito', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
