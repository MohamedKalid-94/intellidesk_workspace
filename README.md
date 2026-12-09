# IntelliDesk Workspace

A private, AI-augmented workspace. Frontend (Next.js) and backend (FastAPI) in one repo.

## Getting started (Windows PowerShell)

```powershell
git clone https://github.com/MohamedKalid-94/intellidesk_workspace.git

cd intellidesk_workspace
npm install
npm install --prefix frontend

cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
cd ..
```

Create `backend/.env` and `frontend/.env.local` from `.env.example`, then run `npm run dev`.

Frontend: http://localhost:3000
Backend: http://localhost:8000/health


https://rkgewxgmkyncfaoudamw.supabase.co