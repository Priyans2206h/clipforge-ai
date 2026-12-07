# ClipForge AI

Turn full YouTube videos or uploaded MP4s into edited short clips (`9:16` or `16:9`) with AI highlight detection and dynamic captions—using a **free local LLM (Ollama)** and **local Whisper** by default, with a modular architecture ready to scale to SaaS.

## Features
- **YouTube URL & File Upload:** Download via `yt-dlp` or upload local videos.
- **Free AI Highlight Detection:** Uses local Ollama (`llama3.2:3b` by default) to pick engaging clips; easily switchable to Gemini, Groq, or OpenAI in `backend/.env`.
- **Aspect Ratios:** `9:16` (Shorts/Reels/TikTok) and `16:9` (YouTube/Widescreen).
- **Caption Styles:** Word Highlight, Bold Pop, Classic Box, or No Captions, with custom highlight color and position (Top / Center / Bottom).
- **Custom Clip Length:** Presets (15–30s, 30–60s, 60–90s) or custom min/max seconds + number of clips.

## Running Locally

### 1. Start the Backend (FastAPI)
```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

### 2. Start the Frontend (Next.js)
```bash
cd frontend
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.
