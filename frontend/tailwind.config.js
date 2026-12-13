/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          950: '#0d0e11',
          900: '#131519',
          850: '#191b20',
          800: '#21242b',
          700: '#2c303a',
          600: '#3a3f4b',
        },
        accent: {
          600: '#059669',
          500: '#10b981',
          400: '#16bd84',
        },
      },
    },
  },
  plugins: [],
}
