/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['class'],
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: '#142C49',
          deep: '#0E2036',
          light: '#244B75',
          soft: '#1D3D63',
        },
        forensic: {
          bg: 'var(--bg-canvas)',
          surface: 'var(--bg-surface)',
          surfaceAlt: 'var(--bg-surface-alt)',
          border: 'var(--border-subtle)',
          text: 'var(--text-primary)',
          muted: 'var(--text-muted)',
          success: '#16865B',
          warning: '#D99A28',
          danger: '#C74747',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: {
        panel: '0 1px 3px rgba(20, 44, 73, 0.06), 0 1px 2px rgba(20, 44, 73, 0.04)',
        elevated: '0 8px 24px rgba(20, 44, 73, 0.10)',
      },
    },
  },
  plugins: [],
}
