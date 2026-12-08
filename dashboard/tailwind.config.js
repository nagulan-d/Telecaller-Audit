/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Inter Variable"', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        bg: '#0B0F0E',
        sidebar: '#101715',
        card: '#151D1A',
        surface: '#1B2621',
        line: '#27342E',
        brand: { DEFAULT: '#10B981', 2: '#34D399', 3: '#6EE7B7' },
        ink: { DEFAULT: '#F3F7F4', 2: '#A1ADA6', 3: '#6B7871' },
        risk: { critical: '#EF4444', high: '#F97316', medium: '#EAB308', low: '#22C55E' },
      },
      boxShadow: { card: '0 1px 2px rgba(0,0,0,.35), 0 8px 24px -12px rgba(0,0,0,.5)' },
    },
  },
  plugins: [],
}
