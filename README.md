
# IntelliDesk Workspace

A private, AI-augmented workspace powered by Next.js and FastAPI.

## Tech Stack

- Frontend: Next.js, React, TypeScript
- Backend: Python, FastAPI
- Database: Supabase
- AI: Google Gemini
- Document processing: PDF extraction and vector-based retrieval

## Getting Started (Windows PowerShell)

### 1. Clone the repository

```powershell
git clone https://github.com/MohamedKalid-94/intellidesk_workspace.git

cd intellidesk_workspace
```

### 2. Configure the frontend

```powershell
cd frontend

npm install

Copy-Item .env.example .env.local

cd ..
```

Add your Supabase credentials to `frontend/.env.local`.

### 3. Configure the backend

```powershell
cd backend

python -m venv venv

venv\Scripts\activate

pip install -r requirements.txt

Copy-Item .env.example .env

cd ..
```

Add your Gemini, Supabase, and Tavily API keys to `backend/.env`.

### 4. Run the backend

Open Terminal 1:

```powershell
cd backend

venv\Scripts\activate

uvicorn main:app --reload --port 8000
```

Backend:
- API: http://localhost:8000
- Health check: http://localhost:8000/health

### 5. Run the frontend

Open Terminal 2:

```powershell
cd frontend

npm run dev
```

Frontend: http://localhost:3000

## Environment Variables

The project requires:

- `frontend/.env.local`
- `backend/.env`

Example files are provided as `.env.example` in each respective folder.

Never commit actual API keys, passwords, or secrets to GitHub.

## Git Collaboration

The Member 1 development branch is:

```bash
member1-task
```

Submit completed changes through a Pull Request to `main`.
