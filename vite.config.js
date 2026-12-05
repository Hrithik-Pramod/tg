import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: './',
  // `npm run dev` + `python run.py` side by side: API calls go to the Python server
  server: { proxy: { '/api': 'http://127.0.0.1:3000' } },
})
