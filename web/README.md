# Lamacast web

Web interface: React 19, TypeScript, Vite, Tailwind CSS 4, i18next (English and Russian).
Node 22 or newer.

```bash
npm install
npm run dev      # development server
npm test         # unit tests
npm run lint     # eslint
npm run format   # prettier check
npm run build    # type check and production build into dist/
```

Texts live in `src/i18n/en.json` and `src/i18n/ru.json`; a test keeps both files in step.
