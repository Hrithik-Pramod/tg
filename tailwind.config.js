/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        sky: { brand: '#87CEEB', soft: '#E0F2FE' },
        leaf: { DEFAULT: '#65A30D', dark: '#5A9E1A', deep: '#4D7C0F', soft: '#ECFCCB' },
        tg: { bg: '#FFFFFF', header: '#F1F5F9', blue: '#2AABEE', button: '#5A9E1A' },
      },
      fontFamily: {
        sans: ['Inter', 'Manrope', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(15,23,42,.04), 0 8px 24px -8px rgba(14,116,144,.15)',
      },
      keyframes: {
        pop: { '0%': { transform: 'scale(.96)', opacity: 0 }, '100%': { transform: 'scale(1)', opacity: 1 } },
        slidein: { '0%': { transform: 'translateY(-8px)', opacity: 0 }, '100%': { transform: 'translateY(0)', opacity: 1 } },
        flash: { '0%,100%': { backgroundColor: 'transparent' }, '50%': { backgroundColor: '#ECFCCB' } },
      },
      animation: {
        pop: 'pop .25s ease-out',
        slidein: 'slidein .3s ease-out',
        flash: 'flash 1.2s ease-in-out 2',
      },
    },
  },
  plugins: [],
}
