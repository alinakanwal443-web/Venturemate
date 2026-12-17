# VentureMate

VentureMate is a Flask business planning and finance project for small ventures in Pakistan.

## Project features

- Gemini business idea and plan generation, launch kit, and business advisor .
- Monthly business budget with income, actual expenses, planned startup costs, category totals, and Gemini budget review.
- Market research log for competitor prices and customer demand signals, including a source and observation date.
- Monthly trend chart and average price/demand table for a selected business segment.
- Linear regression forecasts for the next month's average price and demand score when at least three months of observations exist.
- Clearly labeled fictional sample data for demonstrating the trend dashboard.
- MongoDB Atlas storage for budget targets, finance entries, and market observations when `MONGODB_URI` is configured. Existing saved business plans continue to use `ideas.db` (SQLite).

## Setup

1. Install Python 3.10 or newer.
2. Copy `.env.example` to a new file named `.env` in this folder, or copy your private working `.env` into this folder. The ZIP intentionally does not include API keys.
3. In `.env`, make sure `GEMINI_API_KEY` has your real Gemini API key (not a sample placeholder). For Atlas, add its connection URI. In Atlas, choose **Cluster 0 → Connect → Drivers → Python**. Use a database user and allow your current IP under **Network Access**. Replace every placeholder in the URI. URL-encode special characters in the database password.
4. Open PowerShell in this folder and run:

   ```powershell
   py -m pip install -r requirements.txt
   py app.py
   ```

5. Open `http://127.0.0.1:5000` in your browser. The header shows whether Gemini and Atlas are connected.

If `MONGODB_URI` is omitted, budget and market records are stored in the local SQLite database instead.

## Classroom demo

1. Set a monthly budget and add an income or expense entry.
2. Generate a business plan and import its startup estimates as planned costs.
3. In **Market & ML**, click **Load fictional demo data** to view six months of sample data, trend charts, and linear regression forecasts. Point out that the sample is fictional.
4. Add real observations from customer conversations, shop visits, or competitor offers. Record a source for each observation. After collecting observations in at least three different months, the app will calculate a forecast from that segment's monthly averages.
5. Click **Gemini market brief** to get a Roman Urdu interpretation of the collected data and practical validation steps.

6. Click **Search live web** to ask Gemini to search current public web pages for the selected business segment and location. The app shows the search date and source links. This needs a working `GEMINI_API_KEY` and internet access.

The regression is a simple least-squares trend model, not a guarantee of future prices or demand. The market dashboard analyzes observations entered by the user; it does not scrape live market data.

## New in this version: accounts, admin panel and a colorful UI

- **Login / register** (`/login`). Passwords are hashed; 5 wrong attempts locks that email+IP for 5 minutes.
- **User panel** (`/`): dashboard with trend ticker, market movers with sparklines and ML forecasts, budget snapshot, plan generator, saved ideas, budget, Market & ML, advisor chat. Each user only sees their own ideas and budget.
- **Admin panel** (`/admin`): overview stats, user management (block / promote / delete), publish **market trend updates** that appear on every dashboard, and moderate shared market data.
- **AI help assistant**: the floating 💬 button on every page answers questions about using the site.
- **Themes**: Sunrise, Ocean and Candy (colored dots in the header).

### First run
1. Keep your existing `.env` and add `SECRET_KEY=` (any long random text). Optionally set `ADMIN_EMAIL` and `ADMIN_PASSWORD` (8+ chars) to create the admin automatically. If you skip them, **the first account you register becomes the admin**.
2. Run `py app.py` and open http://127.0.0.1:5000.
3. Existing ideas and budget data from before login existed are assigned to the first admin.
4. Market observations are shared by all users (they feed the trend dashboard); users can delete only their own, admins can delete any.

Before deploying publicly: set `FLASK_DEBUG=false`, use a strong `SECRET_KEY`, and serve over HTTPS.
