/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        noche: '#000000',
        panel: '#0b1220',
        cian: '#00f0ff',
        cianosc: '#0891b2',
        naranja: '#ff8a3d',
        rojo: '#ff2a2a',
        violeta: '#a78bfa',
        verde: '#34d399',
        tenue: '#64748b',
      },
      fontFamily: {
        sans: ['"Segoe UI"', 'system-ui', 'sans-serif'],
        mono: ['"Cascadia Mono"', 'Consolas', 'ui-monospace', 'monospace'],
      },
      keyframes: {
        pulso: { '0%,100%': { opacity: 1 }, '50%': { opacity: 0.35 } },
        barrido: { '0%': { transform: 'translateX(-100%)' }, '100%': { transform: 'translateX(100%)' } },
      },
      animation: { pulso: 'pulso 1s ease-in-out infinite', barrido: 'barrido 2.4s linear infinite' },
    },
  },
  plugins: [],
}
