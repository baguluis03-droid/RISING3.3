# Rising Star: Music Mogul — PRD

## Original Problem Statement
"Substitua o projeto atual pelo projeto do zip e instale e rode ele."
(Replace the current project with the one from the provided zip, then install and run it.)

Artifact: RisingStar_3.0D5.5F6D3.2_NATIVE_IOS_LIQUID_GLASS_HOTFIX.zip

## Architecture
- Frontend: Expo (SDK 54, React Native 0.81, expo-router 6) — file-based routing under /app/frontend/app
- Backend: FastAPI (uvicorn on :8001), all routes under /api prefix, many domain routers
- Database: MongoDB (motor async), DB_NAME=test_database
- App version: 3.0D5.5F6D3.2 — "Native iOS Liquid Glass + Tuned Lower Cards Hotfix"

## Task Done (2026-08-13)
- Replaced /app/backend and /app/frontend with the zip contents via rsync --delete.
- Preserved protected env files: /app/frontend/.env (EXPO_PACKAGER_* + EXPO_PUBLIC_BACKEND_URL) and /app/backend/.env (MONGO_URL, DB_NAME).
- Backend deps satisfied (emergentintegrations 0.2.0 already present); ran pip install -r requirements.txt.
- Frontend deps installed via npm ci (945 packages); postinstall patches applied (Metro Windows path + React Navigation web pointerEvents).
- Fixed env boot blocker: removed `packageManager: npm@10.9.2` + `engines` from package.json so the environment's `yarn expo start` (yarn classic 1.22) no longer crashes on the Corepack field.
- Verified end-to-end: backend /api/config + /api/bootstrap/* respond; world bootstrap completes (progress 100, ready); frontend renders loading → save-selection ("Suas carreiras") screen.

## Notes / Backlog
- Optional AI integrations (EMERGENT_LLM_KEY / GEMINI_API_KEY) are NOT configured. Game core is deterministic and runs without them; only AI cover art / editorial polish would need a key.
- Node runtime is v24 (project declares <23) — runs fine; only benign EBADENGINE warnings.
- The game is a large music-career simulator: careers/slots, releases, Streamify, Billbowl charts, Space social, festivals/events, press/media, economy.
