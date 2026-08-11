Pocket Plan — minimal lobby prototype

What it is
- A tiny FastAPI app with WebSocket-based lobbies.
- Create or join rooms, chat, invite via link, and start a game (host only).

Run locally

1. Create virtualenv and install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Run server:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

3. Open `http://localhost:8000` and use username + room.

Hosting on GitHub Pages / Git
- Static client can be hosted on GitHub Pages, but the WebSocket server must be hosted separately (e.g., Railway, Fly, Render, Replit).
- To host everything together, push this repo to GitHub and deploy the FastAPI app to a Python-friendly host.

Next steps
- Add authentication, persistent rooms, player avatars, and game logic.

Pro gaming UI and Deployment

- I updated the client UI with a dark "pro gaming" theme in `static/style.css` and improved player cards and chat.
- Files added to simplify hosting: `Dockerfile`, `Procfile`.

Deploy quickly via Render (recommended for simplicity):
1. Create a GitHub repository and push this project.
2. Sign in to https://render.com, create a new Web Service and connect your GitHub repo.
3. Use the default build command (Render detects Python). Set the start command to:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

Render will build and run the app, and give you a public URL you can share.

Alternative: Deploy via Docker to any container host (Cloud Run, Fly, etc.) using the provided `Dockerfile`.

Pushing to GitHub example:

```bash
git init
git add .
git commit -m "Initial pro-lobby"
git branch -M main
git remote add origin git@github.com:youruser/yourrepo.git
git push -u origin main
```

If you want, provide your GitHub repo URL and I can generate the exact `git remote` command text for you.
