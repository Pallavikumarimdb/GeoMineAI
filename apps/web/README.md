# GeoMine Web UI (`apps/web`)

Single-page React + TypeScript + Leaflet explorer for the GeoMine IOCG mineral prospectivity API.

## Development

```bash
# Terminal 1: start FastAPI backend on :8000
make api

# Terminal 2: start Vite dev server on :5173 (proxies API paths to :8000)
make web-dev
```

## Scripts

```bash
npm run lint       # ESLint
npm run typecheck  # tsc --noEmit (strict)
npm test           # Vitest + React Testing Library
npm run build      # Typecheck + production bundle -> dist/
npm run gen:api    # Regenerate src/api/generated.ts from ../../docs/openapi.json
```
