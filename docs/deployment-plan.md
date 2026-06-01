# TasteFinder Deployment Plan

This guide outlines the steps required to deploy the TasteFinder application to production, utilizing **Railway** for the FastAPI backend and **Vercel** for the vanilla HTML/JS frontend.

---

## 1. Backend Deployment (Railway)

We will use Railway to host the Python FastAPI backend since it has excellent native support for Python environments and Docker.

### Prerequisites
1. Ensure your `requirements.txt` is fully updated (it should include `fastapi`, `uvicorn`, `httpx`, `pandas`, `pyarrow`, etc.).
2. You must have your `GROQ_API_KEY` ready.
3. Ensure the Zomato parquet dataset (`data/processed/restaurants.parquet`) is committed to your repository so Railway can read it at startup, OR set up a build step to ingest it.

### Deployment Steps
1. **Push to GitHub**: Commit the entire codebase (including the `api` folder, `data` folder, etc.) and push it to a GitHub repository.
2. **Create Railway Project**:
   - Go to [Railway.app](https://railway.app) and sign in.
   - Click **New Project** -> **Deploy from GitHub repo**.
   - Select your Zomato project repository.
3. **Configure Environment Variables**:
   - In your Railway project dashboard, go to the **Variables** tab.
   - Add the following variable:
     - `GROQ_API_KEY`: `<your_groq_api_key>`
4. **Configure Build & Start Commands**:
   - Go to the **Settings** tab -> **Deploy**.
   - **Start Command**: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
   - *Note: Railway automatically injects the `$PORT` environment variable.*
5. **Generate Public URL**:
   - In the **Settings** tab -> **Environment**, click **Generate Domain** under the Public Networking section.
   - **IMPORTANT**: Copy this new Railway URL (e.g., `https://tastefinder-api-production.up.railway.app`). You will need to update the frontend to point to this URL.

---

## 2. Frontend Deployment (Vercel)

We will use Vercel to host the `frontend` folder since it is highly optimized for static site hosting and has a global CDN.

### Prerequisites
Before deploying the frontend, you must update the API base URL in your frontend code so it points to your newly deployed Railway backend, instead of `localhost`.

1. **Update `app.js`**:
   Open `frontend/app.js` and update the two API fetch calls:
   
   **Change Location Fetch:**
   ```javascript
   // Old
   const locRes = await fetch('http://localhost:8000/api/v1/locations');
   // New
   const locRes = await fetch('https://<YOUR_RAILWAY_URL>/api/v1/locations');
   ```
   
   **Change Recommendations Fetch:**
   ```javascript
   // Old
   const response = await fetch('http://localhost:8000/api/v1/recommendations', { ... });
   // New
   const response = await fetch('https://<YOUR_RAILWAY_URL>/api/v1/recommendations', { ... });
   ```
2. Commit and push these changes to GitHub.

### Deployment Steps
1. **Log in to Vercel**: Go to [Vercel.com](https://vercel.com) and log in with GitHub.
2. **Add New Project**:
   - Click **Add New...** -> **Project**.
   - Import your Zomato project repository from GitHub.
3. **Configure Project Settings**:
   - **Framework Preset**: Leave as `Other`.
   - **Root Directory**: Click "Edit" and select the `frontend` directory. *(This tells Vercel to only serve the HTML/CSS/JS files inside the frontend folder).*
   - **Build Command**: Leave empty (since it's just vanilla HTML/CSS).
   - **Output Directory**: Leave empty or set to `.` (current directory).
4. **Deploy**:
   - Click **Deploy**. Vercel will instantly publish your static files.
5. **Verify**:
   - Once complete, Vercel will provide you with a live URL (e.g., `https://tastefinder.vercel.app`).
   - Visit the link, select a location and cuisine, and verify that the frontend successfully communicates with your Railway backend!

---

## 3. CORS Configuration Check

If your frontend is blocked by a CORS error when attempting to fetch data, ensure that `api/main.py` is configured to allow cross-origin requests. 

The current configuration in `api/main.py` is already set up to accept traffic from anywhere (`allow_origins=["*"]`), which means it is ready for production without any further changes:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```
