# JobPulse — Fresher (>8 LPA) Job Discovery & Auto-Apply Platform

A full-stack automation platform built for **Shriya Mohanty** (B.Tech CSE 2026 Fresher, 0 full-time YOE, 2+ internships) that discovers **both already-present and newly-incoming jobs** across public ATS career boards (Greenhouse, Lever, Ashby, Remotive, Arbeitnow), live webhooks/feeds, and Google Sheets (`export?format=xlsx` preserving hyperlinks & Excel dates), applies strict accuracy filtering (**0 YOE fresher eligibility** + **Package > 8 LPA** + **domain/skill profile match**), and automates real ATS applications via Playwright with safe pre-submit review or live auto-submit.

## Project Structure
- `backend/` — FastAPI, SQLite WAL persistence, accuracy engine (CTC normalizer, fresher eligibility classifier, skill/domain scorer), Google Sheet XLSX/hyperlink parser, ATS connectors, SSE live stream, background scheduler, and Playwright auto-applicator.
- `frontend/` — React + TypeScript + Vite dashboard built with semantic HTML, accessible tables/dialogs/tabs, light/dark mode support, and live SSE event streaming.

## Quick Start

### 1. Backend
```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Development)
```bash
cd frontend
npm install
npm run dev
```

Or build the frontend once (`cd frontend && npm run build`) and serve both frontend + backend together at `http://localhost:8000`.

## Deploying on Render

This repository includes a multi-stage [`Dockerfile`](Dockerfile) (Vite frontend build + Python FastAPI + Playwright Chromium) and a [`render.yaml`](render.yaml) Blueprint configured with `/api/health`.

1. Connect `https://github.com/shriya-0802/JobPulse` in the [Render Dashboard](https://dashboard.render.com/) using **New → Blueprint** (reads `render.yaml`) or **New → Web Service** (Docker runtime).
2. *(Optional)* Attach a Render Persistent Disk mounted at `/var/data` and set environment variable `JOBPULSE_DATA_DIR=/var/data` on Starter+ plans if you want SQLite data and uploaded resumes to persist across deploys.
3. Verify `/api/health` returns `{"status": "ok"}`.
