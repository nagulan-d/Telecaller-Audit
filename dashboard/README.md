# CallAudit AI — dashboard (React + Vite + TypeScript + Tailwind)

Unified dashboard for all telecaller-auditing AI mechanisms. **It ships with no predefined or mock data.**
Every number, chart and finding comes from the FastAPI backend (or from a JSON file you import). With no
backend, pages show an honest "Backend not connected" state.

## Run
    npm install
    copy .env.example .env        # optional; set VITE_API_BASE_URL=http://localhost:8000
    npm run dev                   # http://localhost:5173
    npm run typecheck             # run this first: the project could not be compiled where it was written

## Pages (all routed, no login)
Overview · Call Management · AI Call Analysis (+ /calls/:id workspace with 9 tabs) · NLP Intelligence (14 capabilities) ·
Audio Intelligence · Policy & Script · Conversation Quality · Risk & Anomaly · Call Summaries · Telecaller Performance ·
Reports & Analytics · AI Models & Processing · Knowledge Base · Settings

## Adding another AI mechanism / model
1. Add it to `src/config/mechanisms.ts` (card, route, candidate models).
2. Return its status from `GET /api/mechanisms/status`.
3. Add its payload type to `src/types/index.ts` and an endpoint in `src/services/api.ts`.

## Backend contract
All calls live in `src/services/api.ts` (see `types/index.ts` for shapes). Audio emotion/voice uses the
already-built module: `GET /api/audio-analysis/result/{call_id}`; you can also import its `result.json` on the Audio page.
The integrated backend stores call records and raw audio BLOBs in `data/telecaller_audit.sqlite3`. Audio is
materialized in temporary files only while it is being analyzed or streamed; it is not kept in `data/uploads/audio`.

## Not done yet
shadcn/ui CLI components (own Tailwind components used instead), Framer Motion, Wavesurfer.js (waveform is drawn from the real decoded audio),
CSV export for in-page tables, mobile polish pass, automated tests.
