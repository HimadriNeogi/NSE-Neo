/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          950: '#0a0d12',
          900: '#11161f',
          850: '#161c28',
          800: '#1c2433',
          700: '#273247',
        },
        accent: {
          500: '#10b981',
          400: '#34d399',
        },
      },
    },
  },
  plugins: [],
}
