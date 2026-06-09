/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './pages/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
    './app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        // Subtle Dutch palette: House-of-Orange accent + flag red/blue.
        oranje: {
          DEFAULT: '#F2700D', // Dutch orange — primary accent / CTA
          dark: '#D45F08',
          light: '#FFEAD5',
        },
        'nl-red': '#AE1C28', // flag red
        'nl-blue': {
          DEFAULT: '#21468B', // flag / canal blue — user bubbles, trust
          dark: '#1A3870',
        },
      },
      fontFamily: {
        sans: ['Lexend', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
