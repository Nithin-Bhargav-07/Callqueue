# Verification record

## Release audit

- Backend: 31 tests passed on SQLite and on an isolated temporary PostgreSQL cluster, including concurrent duplicate and distinct saves, stale versions, rollback, opt-out, authentication and provider error paths.
- Frontend: TypeScript and Vite production build, Prettier and browser smoke workflows passed. Browser checks covered the four demonstrations (overdue priority, not interested, human correction and AI failure/manual save), draft recovery, conflicting tabs, contradiction warning, duplicate-click guard, keyboard login, desktop page scroll, mobile overflow and logout. This is not a complete accessibility audit.
- Ruff lint and formatting checks passed. `docker compose config --quiet` passed. A separate Docker image was built and an isolated container responded on a custom `PORT` at `/health` using a temporary SQLite database. `/health` is liveness only.
- Live Gemini 3.5 Flash-Lite: two fictional requests through the authenticated audited app returned HTTP 200 from Gemini, including an explicit callback with a parsed timestamp. Earlier frontend verification also returned a Gemini suggestion after a transient upstream HTTP 503. No live test saved a call. Failure scenarios use mocked responses.
- Full npm audit reported no known vulnerabilities. Python dependency audit identified outdated local pip/pytest and image pip; after updating those versions, rechecks of the local environment and exact rebuilt image package versions found no known vulnerabilities. Package versions can change on future builds because Python requirements use version ranges.
- FastAPI/Starlette TestClient emitted an upstream httpx deprecation warning. This did not fail the tests.

## Reproduce

```sh
python -m pytest
python -m pytest --postgres  # requires pgserver; starts a temporary local cluster
python -m ruff check backend scripts
python -m ruff format --check backend scripts
cd frontend
npm run build
npm run format:check
cd ..
python scripts/browser_smoke.py  # requires Playwright and Chromium
docker compose config --quiet
```

The browser script starts its own local app with a temporary SQLite database and test PIN. `BROWSER_EXECUTABLE` can point to an installed Chromium-compatible browser. `SCREENSHOT_DIR` optionally saves fictional screenshots. The isolated PostgreSQL tests create temporary databases and do not use the configured application database. Live Gemini calls incur quota and require configured credentials; do not use real customer notes in a demo.

Public HTTPS hosting, Neon connectivity and the exact deployment configuration have not been tested. Verify them after deployment, including the origin, Secure cookie, login and four demonstrations.
