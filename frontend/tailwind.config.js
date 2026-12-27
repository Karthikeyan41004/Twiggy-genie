/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#FAF7F2',
        parchment: '#F3EDE3',
        charcoal: '#1E2421',
        twiggy: {
          green: '#1B7F4E',
          greenDark: '#14623C',
          greenSoft: '#E6F4EC',
          orange: '#E06D2B',
          orangeSoft: '#FDF0E7',
          border: '#E7E0D5',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
        display: ['"Fraunces"', 'Georgia', 'serif'],
      },
      boxShadow: {
        warm: '0 8px 30px -12px rgba(30, 36, 33, 0.08)',
        card: '0 2px 10px -2px rgba(30, 36, 33, 0.06)',
      },
    },
  },
  plugins: [],
};
