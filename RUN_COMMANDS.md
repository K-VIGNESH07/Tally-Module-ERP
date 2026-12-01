# TallyModular ERP — Local Run Commands

## 1. Quick Start (Single Command)

From the project root (`c:\Users\vigne\Desktop\demo-tally`):

```powershell
.\start.ps1
```

Or double-click `start.bat` (or run `start.bat` in Command Prompt).

---

## 2. Manual Start (Two Terminals)

### Terminal 1 — Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```

### Terminal 2 — Frontend (React + Vite)
```powershell
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
```

---

## 3. First-Time Setup (If Cloning Fresh)

```powershell
copy .env.example .env

cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head

cd ..\frontend
npm install
```

---

## 4. Run Tests & Build Checks

### Backend Tests
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

### Frontend Typecheck & Build
```powershell
cd frontend
npm run build
```

---

## 5. Access URLs & Default Login

- **Web App:** `http://localhost:5173` (LAN: `http://<YOUR-WINDOWS-IP>:5173`)
- **API Docs (Swagger):** `http://localhost:8000/docs`
- **Default Admin:** `admin` / `Admin@123`
