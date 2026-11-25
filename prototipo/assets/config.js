document.documentElement.classList.add('js');
tailwind.config = {
  theme: {
    extend: {
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'monospace']
      },
      colors: {
        ib: { 10: '#edf5ff', 20: '#d0e2ff', 40: '#78a9ff', 60: '#0f62fe', hover: '#0353e9', 70: '#0043ce', 80: '#002d9c' },
        cg: { 10: '#f4f4f4', 20: '#e0e0e0', 30: '#c6c6c6', 50: '#8d8d8d', 60: '#6f6f6f', 70: '#525252', 80: '#393939', 90: '#262626', 100: '#161616' },
        ok: { DEFAULT: '#24a148', bg: '#defbe6', tx: '#0e6027' },
        wr: { DEFAULT: '#f1c21b', bg: '#fcf4d6', tx: '#8a6100' },
        er: { DEFAULT: '#da1e28', bg: '#ffd7d9', tx: '#a2191f' }
      }
    }
  }
};
