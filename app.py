import json
import re
import os
import secrets
import sqlite3
import threading
import time
from datetime import date, datetime
from collections import deque
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from google import genai
from google.genai import types
from werkzeug.exceptions import HTTPException

try:
    from pymongo import MongoClient
    from bson import ObjectId
except ImportError:
    MongoClient = None
    ObjectId = None

# .env aur database ko app.py ke folder mein dhoondho
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
DB_PATH = BASE_DIR / "ideas.db"

API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip() or None
MODEL_NAME = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
# API key missing ho toh fake jawab nahi banega.
client = genai.Client(api_key=API_KEY) if API_KEY else None
MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "venturemate")
mongo_client = (
    MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
    if MONGODB_URI and MongoClient else None
)

def mongo_database():
    if not MONGODB_URI:
        return None
    if mongo_client is None:
        raise RuntimeError(
            "MongoDB URI set hai lekin PyMongo install nahi. requirements.txt install karein."
        )
    return mongo_client[MONGODB_DATABASE]

# Recent names help Gemini avoid giving the same idea repeatedly in this run.
RECENT_IDEAS = deque(maxlen=12)
RECENT_IDEAS_LOCK = threading.Lock()

# Gemini ke jawab ka required JSON format
IDEA_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "name": {"type": "STRING"},
        "category": {"type": "STRING"},
        "budget": {"type": "STRING"},
        "problem": {"type": "STRING"},
        "audience": {"type": "STRING"},
        "solution": {"type": "STRING"},
        "detailed_desc": {"type": "STRING"},
        "cost_total": {"type": "STRING"},
        "cost_estimate": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "item": {"type": "STRING"},
                    "amount": {"type": "INTEGER"}
                },
                "required": ["item", "amount"]
            }
        },
        "score": {"type": "INTEGER"},
        "score_explanation": {"type": "STRING"},
        "risks": {
            "type": "ARRAY",
            "items": {"type": "STRING"}
        },
        "action_plan": {
            "type": "ARRAY",
            "items": {"type": "STRING"}
        },
        "sales_scenarios": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "scenario": {"type": "STRING"},
                    "customers_per_month": {"type": "INTEGER"},
                    "average_price_pkr": {"type": "INTEGER"},
                    "variable_cost_per_customer_pkr": {"type": "INTEGER"},
                    "monthly_fixed_costs_pkr": {"type": "INTEGER"},
                    "assumptions": {"type": "STRING"}
                },
                "required": [
                    "scenario",
                    "customers_per_month",
                    "average_price_pkr",
                    "variable_cost_per_customer_pkr",
                    "monthly_fixed_costs_pkr",
                    "assumptions"
                ]
            }
        }
    },
    "required": [
        "name",
        "category",
        "budget",
        "problem",
        "audience",
        "solution",
        "detailed_desc",
        "cost_total",
        "cost_estimate",
        "score",
        "score_explanation",
        "risks",
        "action_plan",
        "sales_scenarios"
    ]
}

def uid():
    return session.get("uid")

def is_admin():
    with connect_db() as c:
        r = c.execute("SELECT role FROM users WHERE id=?", (uid(),)).fetchone()
    return bool(r and r["role"] == "admin")

def connect_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection

def init_db():
    with connect_db() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS ideas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                category TEXT,
                budget TEXT,
                problem TEXT,
                audience TEXT,
                solution TEXT,
                detailed_desc TEXT,
                cost_total TEXT,
                cost_estimate TEXT,
                score INTEGER,
                score_explanation TEXT,
                risks TEXT,
                action_plan TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS finance_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_type TEXT NOT NULL CHECK(entry_type IN ('income', 'expense', 'planned')),
                category TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount > 0),
                entry_date TEXT NOT NULL,
                note TEXT DEFAULT ''
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS budget_targets (
                month TEXT PRIMARY KEY,
                amount INTEGER NOT NULL CHECK(amount >= 0)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS market_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                segment TEXT NOT NULL,
                observation TEXT NOT NULL,
                observed_price INTEGER,
                demand_score INTEGER NOT NULL CHECK(demand_score BETWEEN 1 AND 5),
                source TEXT NOT NULL,
                observed_on TEXT NOT NULL,
                month TEXT NOT NULL
            )
        """)

init_db()

def ask_gemini(prompt, json_output=False, tools=None):
    """Gemini ko request bhejta hai. Koi sample/fallback jawab nahi deta."""
    if client is None:
        raise RuntimeError(
            "GEMINI_API_KEY nahi mili. Project folder mein .env file check karo."
        )

    config_options = {"temperature": 0.85}

    if tools:
        config_options["tools"] = tools

    if json_output:
        config_options["response_mime_type"] = "application/json"
        config_options["response_schema"] = IDEA_SCHEMA
        # FIX: google_search tool hata diya hai.
        # response_schema + google_search ek saath 503 / overloaded deta hai.

    # 503 / busy hone pe 3 dafa retry
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(**config_options)
            )

            if not response.text:
                raise RuntimeError("Gemini ne khaali jawab diya. Dobara try karo.")

            return response

        except Exception as e:
            msg = str(e).lower()
            if "503" in msg or "unavailable" in msg or "overloaded" in msg:
                print(f"Gemini busy hai, retry {attempt + 1}/3...")
                time.sleep(3 * (attempt + 1))
                continue
            raise e

    raise RuntimeError("Gemini 3 dafa try ke baad bhi busy hai, 1 min baad try karo.")

def grounded_sources(response):
    """Gemini Search grounding se milne wale source links nikaalo."""
    found = []
    candidates = getattr(response, "candidates", None) or []

    for candidate in candidates:
        metadata = getattr(candidate, "grounding_metadata", None)
        chunks = getattr(metadata, "grounding_chunks", None) or []

        for chunk in chunks:
            web = getattr(chunk, "web", None)
            if not web:
                continue

            title = getattr(web, "title", None) or "Market source"
            uri = getattr(web, "uri", None)

            if uri and uri.startswith(("https://", "http://")):
                item = {"title": str(title)[:200], "url": uri}
                if item not in found:
                    found.append(item)

    return found[:8]

def grounded_search_suggestion(response):
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        metadata = getattr(candidate, "grounding_metadata", None)
        entry_point = getattr(metadata, "search_entry_point", None)
        content = getattr(entry_point, "rendered_content", None)
        if content:
            return str(content)
    return ""

def bounded_int(value, *, minimum=0, maximum=20_000_000):
    """Gemini ke numeric assumptions ko safe range mein convert karo."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return minimum

    return max(minimum, min(number, maximum))

def explain_gemini_error(error):
    """API ki technical error ko user ke liye seedha message banata hai."""
    print(f"Gemini error: {type(error).__name__}: {error}")

    if isinstance(error, RuntimeError):
        return str(error)

    message = str(error).lower()

    if "api key" in message or "api_key_invalid" in message:
        return "Gemini API key ghalat hai. .env file mein key check karo."

    if "429" in message or "resource_exhausted" in message:
        return "Gemini ki request limit poori ho gayi hai. Thori dair baad try karo."

    if "503" in message or "unavailable" in message or "overloaded" in message:
        return "Gemini ka server busy hai (503). 1 minute baad dobara try karo."

    if "404" in message or "not_found" in message:
        return (
            f"Gemini model '{MODEL_NAME}' available nahi. "
            "Google AI Studio mein available model check karo."
        )

    return (
        "Gemini se connection nahi ho saka. Internet, API key aur "
        "Google AI Studio ki settings check karo."
    )

@app.route("/api/status", methods=["GET"])
def api_status():
    mongo_connected = False
    if MONGODB_URI and mongo_client is not None:
        try:
            mongo_client.admin.command("ping")
            mongo_connected = True
        except Exception as error:
            print(f"MongoDB Atlas ping failed: {type(error).__name__}")
    return jsonify({
        "ok": True,
        "gemini_configured": client is not None,
        "model": MODEL_NAME,
        "mongodb_configured": bool(MONGODB_URI),
        "mongodb_connected": mongo_connected,
        "finance_storage": "MongoDB Atlas" if MONGODB_URI else "SQLite"
    })

@app.errorhandler(Exception)
def handle_api_error(error):
    if isinstance(error, HTTPException):
        return error
    print(f"Unhandled app error: {type(error).__name__}")
    if request.path.startswith("/api/"):
        message = (
            "MongoDB Atlas se connection nahi ho saka. URI, database user/password "
            "aur Atlas Network Access IP allowlist check karein."
            if MONGODB_URI else "Server request complete nahi kar saka. Flask console check karein."
        )
        return jsonify({"ok": False, "error": message}), 503
    return "Server error", 500

@app.route("/api/generate", methods=["POST"])
def generate_idea():
    data = request.get_json(silent=True) or {}

    budget = str(data.get("budget", "50000"))[:30]
    skills = str(data.get("skills", ""))[:500]
    interests = str(data.get("interests", ""))[:500]
    target_market = str(
        data.get("target_market", "Customers in Pakistan")
    )[:250]
    city = str(data.get("city", "not specified"))[:150]
    time_available = str(data.get("timeAvailable", "3-4 hours"))[:100]
    resources = str(data.get("resources", "not specified"))[:700]

    with RECENT_IDEAS_LOCK:
        recent_names = list(RECENT_IDEAS)

    variation_id = secrets.token_hex(5)
    recent_text = "; ".join(recent_names) if recent_names else "none yet"

    prompt = f"""
You are VentureMate, a careful business-planning advisor for people
starting small businesses in Pakistan.

Write a detailed, practical business plan in friendly Roman Urdu with
familiar English business terms. Personalize every section to the user's
budget, skills, interests, city, customers, time, and reusable resources.
This request has variation ID {variation_id}; use it to explore a fresh angle.

USER DETAILS
- Starting budget: PKR {budget}
- Skills: {skills or "not provided"}
- Interests: {interests or "not provided"}
- Target customers: {target_market or "not provided"}
- City or area: {city}
- Time available each day: {time_available}
- Tools, materials, supplies, or space already owned or reusable:
  {resources}
- Recently suggested idea names to avoid repeating: {recent_text}

PLANNING RULES
1. Generate a materially different business concept from the recently suggested
   names. Vary the customer niche, offer, delivery channel, or business model.
   Do not just rename the same idea. If the user names a specific idea in their
   interests/resources, improve that idea instead of replacing it.
2. Use the user's existing skills and reusable supplies first. List only
   genuinely missing items as new startup costs.
3. Keep cost_estimate within the user's stated budget. Use PKR and label prices
   as estimates unless a current source supports the figure.
4. Use current Pakistan/city market signals where available. Give the place and date/context for findings. Never present search snippets
   as a complete market-size study. If good local evidence is unavailable, say
   so clearly and give a low-cost research plan instead of inventing numbers.
5. In detailed_desc, provide these clear sections in plain text:
   MARKET SNAPSHOT (current sourced facts vs assumptions kept separate),
   TARGET CUSTOMER & POSITIONING, OFFER & PRICING, STARTUP SETUP,
   MARKET LAUNCH PLAN (channels, sample message/offer, first 10 customers,
   and week-one actions), SALES & PROFIT SCENARIOS, BREAK-EVEN, and
   WHAT TO VERIFY BEFORE SPENDING.
6. Give conservative, base, and optimistic monthly sales/profit scenarios.
   For each sales_scenarios item, state monthly customers, average price PKR,
   variable cost per customer PKR, monthly fixed costs PKR, and assumptions.
   The server will calculate revenue/profit from those assumptions. These are
   planning scenarios before tax, owner salary, and financing; not promises.
   If inputs are unknown, state assumptions rather than claiming averages.
7. Include at least 4 specific risks with practical mitigations, including
   demand, cash-flow, operations/safety, and competition or platform risk.
8. Give exactly 4 action_plan entries, one for each of the first 4 weeks,
   with measurable steps and a small demand test before major spending.
9. Give an honest fit score from 1 to 100 and explain the main uncertainty.
10. For services such as nail art, include hygiene and safe supply use; never
    recommend reusing disposable or unsafe items.
11. detailed_desc is plain text, not HTML. Keep it specific and substantial,
    around 500–800 words when enough grounded information is available.
12. Return exactly 3 sales_scenarios in this order: conservative, base,
    optimistic. Keep the optimistic scenario plausible for a new small venture.

Return only JSON matching the required response structure.
"""

    try:
        response = ask_gemini(prompt, json_output=True)
        idea = json.loads(response.text.strip())

        if not isinstance(idea, dict) or not idea.get("name"):
            raise ValueError("Gemini ka jawab required format mein nahi tha.")

        # Repeat name aaye toh ek baar naya variation mangte hain.
        if idea["name"].strip().casefold() in {
            name.casefold() for name in recent_names
        }:
            retry_prompt = (
                prompt
                + "\nThe draft repeated a recent name. Create a genuinely "
                  "different concept and offer now; do not repeat any excluded name."
            )
            response = ask_gemini(retry_prompt, json_output=True)
            idea = json.loads(response.text.strip())

            if not isinstance(idea, dict) or not idea.get("name"):
                raise ValueError("Gemini ka jawab required format mein nahi tha.")

        # User ka budget result mein dikhate hain.
        idea["budget"] = f"PKR {budget}"

        # Sales scenarios ki arithmetic server khud calculate karta hai.
        profit_lines = [
            "\n\nMONTHLY SALES & PROFIT SCENARIOS "
            "(PKR; server-calculated)"
        ]
        scenarios = idea.get("sales_scenarios", [])

        if isinstance(scenarios, list):
            for scenario in scenarios[:3]:
                if not isinstance(scenario, dict):
                    continue

                customers = bounded_int(
                    scenario.get("customers_per_month"),
                    maximum=100_000
                )
                price = bounded_int(scenario.get("average_price_pkr"))
                variable = bounded_int(
                    scenario.get("variable_cost_per_customer_pkr")
                )
                fixed = bounded_int(
                    scenario.get("monthly_fixed_costs_pkr")
                )

                revenue = customers * price
                variable_total = customers * variable
                operating_profit = revenue - variable_total - fixed
                contribution = price - variable

                break_even = (
                    (fixed + contribution - 1) // contribution
                    if contribution > 0
                    else None
                )

                label = str(scenario.get("scenario", "Scenario"))[:40]
                assumptions = str(scenario.get("assumptions", ""))[:400]

                if break_even is not None:
                    break_even_text = (
                        f"Break-even: about {break_even} customers/month. "
                    )
                else:
                    break_even_text = (
                        "Break-even is not reached at this price/cost mix. "
                    )

                profit_lines.append(
                    f"- {label}: {customers} customers x PKR {price:,} = "
                    f"PKR {revenue:,} revenue; variable costs "
                    f"PKR {variable_total:,}; fixed costs PKR {fixed:,}; "
                    f"estimated operating profit PKR {operating_profit:,} "
                    f"before tax/owner salary. {break_even_text}"
                    f"Assumptions: {assumptions}"
                )

        if len(profit_lines) == 1:
            profit_lines.append(
                "Gemini did not return usable scenario assumptions; verify "
                "prices, monthly costs, and customer counts before relying "
                "on a profit estimate."
            )

        # Grounding se mile hue source links plan mein add hote hain.
        sources = grounded_sources(response)

        if sources:
            source_block = "\n\nMARKET SOURCES CHECKED\n" + "\n".join(
                f"- {source['title']}: {source['url']}"
                for source in sources
            )
        else:
            source_block = (
                "\n\nMARKET SOURCES CHECKED\n"
                "Gemini did not return verifiable web citations for this "
                "request. Treat market figures as assumptions and validate "
                "them locally."
            )

        idea["detailed_desc"] = (
            str(idea.get("detailed_desc", ""))
            + "\n".join(profit_lines)
            + source_block
        )

        with RECENT_IDEAS_LOCK:
            RECENT_IDEAS.append(str(idea["name"]).strip())

        return jsonify({
            "ok": True,
            "idea": idea,
            "model": MODEL_NAME
        })

    except Exception as error:
        return jsonify({
            "ok": False,
            "error": explain_gemini_error(error)
        }), 503

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()[:3000]

    if not message:
        return jsonify({
            "ok": False,
            "error": "Apna sawal likho, phir send karo."
        }), 400

    if data.get("mode") == "help":
        prompt = f"""
You are the VentureMate Help Assistant inside the VentureMate website. Help the
user fix problems or find features. Reply in the language the user writes in
(Roman Urdu or English), in short friendly steps. Site map: Dashboard (market
trend updates, budget snapshot), Plan Generator (AI business plan, save idea),
My Ideas (saved plans), Budget (monthly target, income/expenses/planned costs,
AI review), Market & ML (log observations, trend chart, regression forecast,
fictional demo data, AI brief, live web search), Advisor (chat), and the Profile
menu (change name/password, log out). Errors about Gemini usually mean the
GEMINI_API_KEY in .env is missing or the quota is used up; MongoDB errors mean
the Atlas URI or IP allowlist needs checking. Never ask for passwords or keys.
If you do not know, say so and suggest contacting the admin.
User's question:
{message}
"""
    else:
        prompt = f"""
You are VentureMate, a thoughtful small-business advisor for Pakistan.
Reply in the user's Roman Urdu and English mix. Be friendly, practical,
and clear. Do not promise profit or invent current market facts.
If the user gives a specific business, answer about that business.
User's message:
{message}
"""

    try:
        response = ask_gemini(prompt)
        reply = response.text.strip()

        return jsonify({
            "ok": True,
            "reply": reply,
            "model": MODEL_NAME
        })

    except Exception as error:
        return jsonify({
            "ok": False,
            "error": explain_gemini_error(error)
        }), 503

def decode_json_list(value):
    try:
        result = json.loads(value or "[]")
        return result if isinstance(result, list) else []
    except (json.JSONDecodeError, TypeError):
        return []

def finance_summary(month):
    database = mongo_database()
    if database is not None:
        entries = list(database.finance_entries.find({"month": month, "user_id": uid()}).sort([
            ("entry_date", -1), ("_id", -1)
        ]))
        target_row = database.budget_targets.find_one({"month": month, "user_id": uid()})
        entries = [
            {"id": str(row["_id"]), "entry_type": row["entry_type"],
             "category": row["category"], "amount": row["amount"],
             "entry_date": row["entry_date"], "note": row.get("note", "")}
            for row in entries
        ]
        target = target_row["amount"] if target_row else 0
    else:
        with connect_db() as connection:
            entries = [dict(row) for row in connection.execute(
                "SELECT * FROM finance_entries WHERE substr(entry_date, 1, 7) = ? AND user_id = ? "
                "ORDER BY entry_date DESC, id DESC", (month, uid())
            ).fetchall()]
            target_row = connection.execute(
                "SELECT amount FROM budget_targets_u WHERE month = ? AND user_id = ?", (month, uid())
            ).fetchone()
            target = target_row["amount"] if target_row else 0

    income = sum(row["amount"] for row in entries if row["entry_type"] == "income")
    expenses = sum(row["amount"] for row in entries if row["entry_type"] == "expense")
    planned = sum(row["amount"] for row in entries if row["entry_type"] == "planned")
    categories = {}
    for row in entries:
        if row["entry_type"] == "expense":
            categories[row["category"]] = categories.get(row["category"], 0) + row["amount"]

    return {
        "month": month,
        "target": target,
        "income": income,
        "expenses": expenses,
        "planned": planned,
        "balance": income - expenses,
        "remaining": (target - expenses - planned) if target > 0 else None,
        "categories": [{"category": key, "amount": value} for key, value in sorted(categories.items(), key=lambda item: -item[1])],
        "entries": entries
    }

@app.route("/api/finance", methods=["GET", "POST"])
def finance_entries():
    if request.method == "GET":
        month = request.args.get("month", date.today().strftime("%Y-%m"))
        try:
            datetime.strptime(month, "%Y-%m")
        except ValueError:
            return jsonify({"ok": False, "error": "Month YYYY-MM format mein bhejo."}), 400
        return jsonify({"ok": True, **finance_summary(month)})

    data = request.get_json(silent=True) or {}
    entry_type = str(data.get("entry_type", ""))
    category = str(data.get("category", "")).strip()[:60]
    note = str(data.get("note", "")).strip()[:300]
    entry_date = str(data.get("entry_date", ""))
    try:
        amount = int(data.get("amount", 0))
        datetime.strptime(entry_date, "%Y-%m-%d")
    except (ValueError, TypeError, OverflowError):
        return jsonify({"ok": False, "error": "Amount aur date sahi enter karein."}), 400
    if entry_type not in ("income", "expense", "planned") or not category or amount < 1 or amount > 20_000_000:
        return jsonify({"ok": False, "error": "Type, category aur PKR 1–20,000,000 amount required hai."}), 400

    database = mongo_database()
    if database is not None:
        result = database.finance_entries.insert_one({
            "entry_type": entry_type, "category": category, "amount": amount,
            "entry_date": entry_date, "month": entry_date[:7], "note": note,
            "user_id": uid()
        })
        entry_id = str(result.inserted_id)
    else:
        with connect_db() as connection:
            cursor = connection.execute(
                "INSERT INTO finance_entries (entry_type, category, amount, entry_date, note, user_id) VALUES (?, ?, ?, ?, ?, ?)",
                (entry_type, category, amount, entry_date, note, uid())
            )
        entry_id = cursor.lastrowid
    return jsonify({"ok": True, "id": entry_id, **finance_summary(entry_date[:7])})

@app.route("/api/finance/<entry_id>", methods=["DELETE"])
def delete_finance_entry(entry_id):
    database = mongo_database()
    if database is not None:
        if ObjectId is None or not ObjectId.is_valid(entry_id):
            return jsonify({"ok": False, "error": "Transaction ID valid nahi."}), 400
        database.finance_entries.delete_one({"_id": ObjectId(entry_id), "user_id": uid()})
    else:
        try:
            local_id = int(entry_id)
        except ValueError:
            return jsonify({"ok": False, "error": "Transaction ID valid nahi."}), 400
        with connect_db() as connection:
            connection.execute("DELETE FROM finance_entries WHERE id = ? AND user_id = ?", (local_id, uid()))
    return jsonify({"ok": True})

@app.route("/api/finance/target", methods=["POST"])
def save_budget_target():
    data = request.get_json(silent=True) or {}
    month = str(data.get("month", ""))
    try:
        datetime.strptime(month, "%Y-%m")
        amount = int(data.get("amount", -1))
    except (ValueError, TypeError, OverflowError):
        return jsonify({"ok": False, "error": "Month ya budget amount sahi nahi."}), 400
    if amount < 0 or amount > 20_000_000:
        return jsonify({"ok": False, "error": "Budget PKR 0–20,000,000 ke darmiyan hona chahiye."}), 400
    database = mongo_database()
    if database is not None:
        database.budget_targets.update_one(
            {"month": month, "user_id": uid()}, {"$set": {"amount": amount}}, upsert=True
        )
    else:
        with connect_db() as connection:
            connection.execute(
                "INSERT INTO budget_targets_u (user_id, month, amount) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, month) DO UPDATE SET amount = excluded.amount", (uid(), month, amount)
            )
    return jsonify({"ok": True, **finance_summary(month)})

@app.route("/api/finance/insights", methods=["POST"])
def finance_insights():
    data = request.get_json(silent=True) or {}
    month = str(data.get("month", date.today().strftime("%Y-%m")))
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        return jsonify({"ok": False, "error": "Month YYYY-MM format mein bhejo."}), 400
    summary = finance_summary(month)
    prompt = (
        "You are VentureMate, a practical small-business budget coach for Pakistan. "
        "Use only these recorded figures, reply in concise Roman Urdu, distinguish "
        "facts from suggestions, and give three actionable steps. Do not claim "
        "tax/accounting certainty or invent missing figures.\n"
        f"Month: {month}; planned budget PKR {summary['target']}; "
        f"recorded income PKR {summary['income']}; actual expenses PKR {summary['expenses']}; "
        f"planned costs PKR {summary['planned']}; "
        f"cash difference PKR {summary['balance']}; category expenses: {summary['categories']}; "
        f"entry count: {len(summary['entries'])}."
    )
    try:
        response = ask_gemini(prompt)
        return jsonify({"ok": True, "insight": response.text.strip(), "summary": summary})
    except Exception as error:
        return jsonify({"ok": False, "error": explain_gemini_error(error)}), 503

def get_market_observations(segment=None):
    database = mongo_database()
    if database is not None:
        query = {"segment_key": segment.casefold()} if segment else {}
        rows = list(database.market_observations.find(query).sort([
            ("observed_on", -1), ("_id", -1)
        ]).limit(500))
        return [
            {"id": str(row["_id"]), "segment": row["segment"],
             "observation": row["observation"], "observed_price": row.get("observed_price"),
             "demand_score": row["demand_score"], "source": row["source"],
             "observed_on": row["observed_on"], "month": row["month"]}
            for row in rows
        ]
    with connect_db() as connection:
        if segment:
            rows = connection.execute(
                "SELECT * FROM market_observations WHERE lower(segment) = ? "
                "ORDER BY observed_on DESC, id DESC LIMIT 500", (segment.casefold(),)
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM market_observations ORDER BY observed_on DESC, id DESC LIMIT 500"
            ).fetchall()
    return [dict(row) for row in rows]

def linear_regression_forecast(points, *, lower=0, upper=None):
    """Fit a simple least-squares line against calendar month indexes."""
    if len(points) < 3:
        return {"value": None, "trend": "not enough data", "months_used": len(points)}
    xs = [int(point[0][:4]) * 12 + int(point[0][5:7]) - 1 for point in points]
    ys = [float(point[1]) for point in points]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if not denominator:
        return {"value": None, "trend": "not enough data", "months_used": len(points)}
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denominator
    intercept = mean_y - slope * mean_x
    predicted = max(lower, slope * (max(xs) + 1) + intercept)
    if upper is not None:
        predicted = min(upper, predicted)
    trend = "rising" if slope > 0.08 else "falling" if slope < -0.08 else "stable"
    next_index = max(xs) + 1
    year, month_zero = divmod(next_index, 12)
    return {
        "value": round(predicted, 1), "trend": trend,
        "slope_per_month": round(slope, 2), "months_used": len(points),
        "forecast_month": f"{year:04d}-{month_zero + 1:02d}"
    }

def market_analysis(segment):
    observations = get_market_observations(segment)
    grouped = {}
    for row in observations:
        stats = grouped.setdefault(row["month"], {"count": 0, "prices": [], "demands": []})
        stats["count"] += 1
        if row.get("observed_price") is not None:
            stats["prices"].append(row["observed_price"])
        stats["demands"].append(row["demand_score"])
    monthly = []
    for month in sorted(grouped):
        stats = grouped[month]
        monthly.append({
            "month": month, "observations": stats["count"],
            "average_price": round(sum(stats["prices"]) / len(stats["prices"])) if stats["prices"] else None,
            "average_demand": round(sum(stats["demands"]) / len(stats["demands"]), 2)
        })
    price_points = [(item["month"], item["average_price"]) for item in monthly if item["average_price"] is not None]
    demand_points = [(item["month"], item["average_demand"]) for item in monthly]
    return {
        "segment": segment, "observation_count": len(observations),
        "monthly": monthly,
        "forecast": {
            "average_price": linear_regression_forecast(price_points),
            "demand_score": linear_regression_forecast(demand_points, lower=1, upper=5)
        },
        "observations": observations
    }

@app.route("/api/market", methods=["GET", "POST"])
def market_observations_api():
    if request.method == "GET":
        segment = request.args.get("segment", "").strip()[:100]
        observations = get_market_observations(segment or None)
        segments = sorted({row["segment"] for row in get_market_observations()})
        return jsonify({"ok": True, "observations": observations, "segments": segments})
    data = request.get_json(silent=True) or {}
    segment = str(data.get("segment", "")).strip()[:100]
    observation = str(data.get("observation", "")).strip()[:400]
    source = str(data.get("source", "")).strip()[:200]
    observed_on = str(data.get("observed_on", ""))
    try:
        demand_score = int(data.get("demand_score", 0))
        observed_price = data.get("observed_price")
        observed_price = int(observed_price) if observed_price not in (None, "") else None
        datetime.strptime(observed_on, "%Y-%m-%d")
    except (ValueError, TypeError, OverflowError):
        return jsonify({"ok": False, "error": "Date, demand score aur price sahi enter karein."}), 400
    if (not segment or not observation or not source or demand_score < 1 or demand_score > 5
            or (observed_price is not None and (observed_price < 0 or observed_price > 20_000_000))):
        return jsonify({"ok": False, "error": "Segment, observation, source, 1–5 demand score aur valid price enter karein."}), 400
    month = observed_on[:7]
    database = mongo_database()
    if database is not None:
        database.market_observations.insert_one({
            "segment": segment, "segment_key": segment.casefold(),
            "observation": observation, "observed_price": observed_price,
            "demand_score": demand_score, "source": source,
            "observed_on": observed_on, "month": month, "user_id": uid()
        })
    else:
        with connect_db() as connection:
            connection.execute(
                "INSERT INTO market_observations (segment, observation, observed_price, demand_score, source, observed_on, month, user_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (segment, observation, observed_price, demand_score, source, observed_on, month, uid())
            )
    return jsonify({"ok": True, "analysis": market_analysis(segment)})

@app.route("/api/market/<entry_id>", methods=["DELETE"])
def delete_market_observation(entry_id):
    database = mongo_database()
    if database is not None:
        if ObjectId is None or not ObjectId.is_valid(entry_id):
            return jsonify({"ok": False, "error": "Observation ID valid nahi."}), 400
        database.market_observations.delete_one({"_id": ObjectId(entry_id), **({} if is_admin() else {"user_id": uid()})})
    else:
        try:
            local_id = int(entry_id)
        except ValueError:
            return jsonify({"ok": False, "error": "Observation ID valid nahi."}), 400
        with connect_db() as connection:
            if is_admin():
                connection.execute("DELETE FROM market_observations WHERE id = ?", (local_id,))
            else:
                connection.execute("DELETE FROM market_observations WHERE id = ? AND user_id = ?", (local_id, uid()))
    return jsonify({"ok": True})

@app.route("/api/market/analysis", methods=["GET"])
def analyze_market():
    segment = request.args.get("segment", "").strip()[:100]
    if not segment:
        return jsonify({"ok": False, "error": "Pehle market segment select karein."}), 400
    return jsonify({"ok": True, **market_analysis(segment)})

@app.route("/api/market/demo", methods=["POST"])
def load_market_demo():
    segment = "Sample Home Bakery (fictional)"
    if get_market_observations(segment):
        return jsonify({"ok": True, "already_loaded": True, **market_analysis(segment)})
    now = date.today()
    this_index = now.year * 12 + now.month - 1
    prices = [1200, 1300, 1400, 1500, 1600, 1750]
    demands = [2, 2, 3, 3, 4, 4]
    samples = []
    for offset, (price, demand) in enumerate(zip(prices, demands)):
        index = this_index - (5 - offset)
        year, month_zero = divmod(index, 12)
        month = f"{year:04d}-{month_zero + 1:02d}"
        samples.append({
            "segment": segment, "segment_key": segment.casefold(),
            "observation": "Fictional demo: sample competitor mini-cake offer and customer-interest signal.",
            "observed_price": price, "demand_score": demand,
            "source": "Fictional demo dataset (not real market research)",
            "observed_on": f"{month}-15", "month": month
        })
    database = mongo_database()
    if database is not None:
        database.market_observations.insert_many(samples)
    else:
        with connect_db() as connection:
            connection.executemany(
                "INSERT INTO market_observations (segment, observation, observed_price, demand_score, source, observed_on, month) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(row["segment"], row["observation"], row["observed_price"], row["demand_score"], row["source"], row["observed_on"], row["month"]) for row in samples]
            )
    return jsonify({"ok": True, "already_loaded": False, **market_analysis(segment)})

@app.route("/api/market/insights", methods=["POST"])
def market_insights():
    data = request.get_json(silent=True) or {}
    segment = str(data.get("segment", "")).strip()[:100]
    if not segment:
        return jsonify({"ok": False, "error": "Market segment select karein."}), 400
    analysis = market_analysis(segment)
    if not analysis["observations"]:
        return jsonify({"ok": False, "error": "Pehle is segment ki market observations add karein."}), 400
    prompt = (
        "You are VentureMate, a cautious small-business market research coach in Pakistan. "
        "Analyze only this user-collected sample. Reply in concise Roman Urdu. Clearly state "
        "that it is not a complete market survey, separate recorded facts from hypotheses, "
        "and suggest three low-cost ways to validate the signal. Do not invent market-wide "
        "statistics or claim causation.\n"
        f"Segment: {segment}; monthly observations and averages: {analysis['monthly']}; "
        f"linear-regression next-month estimates: {analysis['forecast']}; "
        f"sample records: {analysis['observations'][:30]}"
    )
    try:
        response = ask_gemini(prompt)
        return jsonify({"ok": True, "insight": response.text.strip()})
    except Exception as error:
        return jsonify({"ok": False, "error": explain_gemini_error(error)}), 503

@app.route("/api/market/live-search", methods=["POST"])
def live_market_search():
    data = request.get_json(silent=True) or {}
    segment = str(data.get("segment", "")).strip()[:120]
    city = str(data.get("city", "Pakistan")).strip()[:100] or "Pakistan"
    if not segment:
        return jsonify({"ok": False, "error": "Market segment enter ya select karein."}), 400
    today = date.today().isoformat()
    prompt = f"""
You are VentureMate's live market research assistant for small businesses.
Use Google Search to find current, public web information relevant to this
business segment and location. Search for recent customer demand signals,
competitor offers, public prices, and relevant business trends. Prioritize
Pakistan and {city}; use the latest available sources and mention publication
dates when available. Search date: {today}.

Business segment: {segment}
Location: {city}

Write a short Roman Urdu report with:
1. What current sources say (separate each sourced fact from your interpretation).
2. Public competitor prices or offers when reliably available; never invent prices.
3. Three source-based opportunities or risks for a small new business.
4. Three low-cost checks the student can do locally before spending.
If good local evidence is missing, say that clearly and widen the search to Pakistan.
This is a quick web scan, not a complete market-size study. Do not present old
information as current. Do not use uncited claims.
"""
    try:
        response = ask_gemini(
            prompt,
            tools=[types.Tool(google_search=types.GoogleSearch())]
        )
        return jsonify({
            "ok": True,
            "report": response.text.strip(),
            "sources": grounded_sources(response),
            "search_suggestion": grounded_search_suggestion(response),
            "searched_on": today,
            "model": MODEL_NAME
        })
    except Exception as error:
        return jsonify({"ok": False, "error": explain_gemini_error(error)}), 503

@app.route("/api/ideas", methods=["GET"])
def get_ideas():
    with connect_db() as connection:
        rows = connection.execute(
            "SELECT * FROM ideas WHERE user_id = ? ORDER BY id DESC", (uid(),)
        ).fetchall()

    ideas = []

    for row in rows:
        ideas.append({
            "id": row["id"],
            "name": row["name"],
            "category": row["category"],
            "budget": row["budget"],
            "problem": row["problem"],
            "audience": row["audience"],
            "solution": row["solution"],
            "detailed_desc": row["detailed_desc"],
            "cost_total": row["cost_total"],
            "cost_estimate": decode_json_list(row["cost_estimate"]),
            "score": row["score"],
            "score_explanation": row["score_explanation"],
            "risks": decode_json_list(row["risks"]),
            "action_plan": decode_json_list(row["action_plan"])
        })

    return jsonify({"ok": True, "ideas": ideas})

@app.route("/api/ideas", methods=["POST"])
def save_idea():
    data = request.get_json(silent=True) or {}

    if not data.get("name"):
        return jsonify({
            "ok": False,
            "error": "Save karne ke liye idea ka naam chahiye."
        }), 400

    fields = [
        "name",
        "category",
        "budget",
        "problem",
        "audience",
        "solution",
        "detailed_desc",
        "cost_total"
    ]

    values = [
        str(data.get(field, ""))[
            :20000 if field == "detailed_desc" else 5000
        ]
        for field in fields
    ]

    values.extend([
        json.dumps(data.get("cost_estimate", []), ensure_ascii=False),
        int(data.get("score", 0) or 0),
        str(data.get("score_explanation", ""))[:1000],
        json.dumps(data.get("risks", []), ensure_ascii=False),
        json.dumps(data.get("action_plan", []), ensure_ascii=False)
    ])

    with connect_db() as connection:
        cursor = connection.execute("""
            INSERT INTO ideas (
                name, category, budget, problem, audience, solution,
                detailed_desc, cost_total, cost_estimate, score,
                score_explanation, risks, action_plan, user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, values + [uid()])

        idea_id = cursor.lastrowid

    return jsonify({"ok": True, "id": idea_id})

@app.route("/api/ideas/<int:idea_id>", methods=["DELETE"])
def delete_idea(idea_id):
    with connect_db() as connection:
        connection.execute(
            "DELETE FROM ideas WHERE id = ? AND user_id = ?",
            (idea_id, uid())
        )

    return jsonify({"ok": True})

@app.route("/api/trends", methods=["GET"])
def trends():
    # Inspiration only. These are not live or verified market trends.
    ideas = [
        {
            "name": "Nail art service from home",
            "category": "Beauty service",
            "signal": "Idea to validate",
            "note": (
                "Start with the tools you already own, show sample designs, "
                "and check local customer interest before buying more supplies."
            )
        },
        {
            "name": "Short-form video editing",
            "category": "Digital service",
            "signal": "Idea to validate",
            "note": (
                "Make a sample edit and ask a few local shops or creators "
                "whether they would pay for a small package."
            )
        },
        {
            "name": "Made-to-order gift bundles",
            "category": "Home business",
            "signal": "Idea to validate",
            "note": (
                "Show a few designs and take interest or pre-orders before "
                "buying a large amount of stock."
            )
        }
    ]

    return jsonify({
        "ok": True,
        "trends": ideas,
        "label": "Starting ideas only — not live market data"
    })

@app.route("/api/launch-kit", methods=["POST"])
def launch_kit():
    d = request.get_json(silent=True) or {}
    if not str(d.get("name", "")).strip():
        return jsonify({"ok": False, "error": "Pehle ek idea select karein ya plan generate karein."}), 400
    facts = "\n".join(f"{k}: {str(d.get(k, ''))[:600]}" for k in ("name", "category", "problem", "audience", "solution", "city"))
    prompt = (
        "You are VentureMate, helping a first-time small business owner in Pakistan launch. "
        "Write in friendly Roman Urdu mixed with simple English. Do not invent prices, "
        "reviews, awards or customer numbers. Use exactly these three headings, each on its own line:\n"
        "### INSTAGRAM\nA bio (max 150 characters) and one first launch caption with hashtags.\n"
        "### WHATSAPP\nA short friendly announcement message for contacts.\n"
        "### QUESTIONS\nFive short customer-discovery questions as a numbered list.\n\n"
        f"Business details:\n{facts}"
    )
    try:
        text = ask_gemini(prompt).text.strip()
        parts = {}
        for key in ("INSTAGRAM", "WHATSAPP", "QUESTIONS"):
            m = re.search(rf"###\s*{key}\s*\n(.*?)(?=\n###\s|\Z)", text, re.S)
            parts[key.lower()] = m.group(1).strip() if m else ""
        if not any(parts.values()):
            parts["instagram"] = text
        return jsonify({"ok": True, **parts})
    except Exception as error:
        return jsonify({"ok": False, "error": explain_gemini_error(error)}), 503

from auth import init_auth
init_auth(app, connect_db, get_market_observations, market_analysis, finance_summary, mongo_database)

if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "true").lower() == "true"

    # Key ko expose kiye baghair configuration message.
    # Debug reloader ho toh message sirf serving process mein print hoga.
    if not debug_mode or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        if client is not None:
            print(
                f"Gemini API key loaded from .env. "
                f"Model configured: {MODEL_NAME}"
            )
        else:
            print("Gemini API key missing. Add it to the .env file.")

    app.run(debug=debug_mode, port=int(os.getenv("PORT", "5000")))
