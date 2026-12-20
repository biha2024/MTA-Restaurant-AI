from flask import Flask, render_template, request, jsonify
from google import genai
from dotenv import load_dotenv
from datetime import datetime, date, time
import sqlite3
import os
import re

load_dotenv()

app = Flask(__name__)

DB_NAME = "restaurant.db"
API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = "gemini-4-helium"

client = genai.Client(api_key=API_KEY) if API_KEY else None

MENU = {
    "Chicken Burger": 1500,
    "Cheese Pizza": 2500,
    "Fried Rice": 1200,
    "Chicken Kottu": 1400,
    "Pasta": 1800
}

OPENING_HOURS = "10:00 AM to 10:00 PM"


def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                guests INTEGER NOT NULL
            )
        """)


def get_menu_text():
    return "\n".join(
        f"{item}: Rs. {price:,}"
        for item, price in MENU.items()
    )


def instant_reply(message):
    text = message.lower().strip()

    # Greetings
    if re.fullmatch(
        r"(hi|hello|hey|good morning|good evening)[!?. ]*",
        text
    ):
        return (
            "👋 Hello! Welcome to MTA Restaurant. "
            "How can I help you with our menu or reservations?"
        )

    # Menu and prices
    if any(word in text for word in [
        "menu", "price", "food list",
        "මෙනු", "මිල", "කෑම ලැයිස්තුව"
    ]):
        return "🍽️ Our Menu:\n" + get_menu_text()

    # Opening hours
    if any(word in text for word in [
        "opening hours", "closing time",
        "open time", "what time",
        "විවෘත", "වහන්නේ"
    ]):
        return f"🕒 Our demo opening hours are {OPENING_HOURS}."

    # Table reservations
    if any(word in text for word in [
        "reservation", "book a table",
        "table booking", "reserve a table",
        "මේසයක් වෙන්"
    ]):
        return (
            "📅 You can request a table using "
            "our reservation form. "
            "Your booking is not confirmed yet."
        )

    # Thanks
    if re.fullmatch(
        r"(thanks|thank you)[!?. ]*",
        text
    ):
        return "❤️ You're welcome! Thank you for visiting."

    return None


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()

    if not message:
        return jsonify({
            "reply": "Please enter a message."
        }), 400

    if len(message) > 1000:
        return jsonify({
            "reply": "Please keep your message under 1000 characters."
        }), 400

    # Instant restaurant answers
    fast_reply = instant_reply(message)

    if fast_reply is not None:
        return jsonify({"reply": fast_reply})

    # Gemini AI for restaurant-related questions
    if not client:
        return jsonify({
            "reply": (
                "AI is temporarily unavailable. "
                "You can still ask about our menu, "
                "opening hours and reservations."
            )
        })

    system_prompt = f"""
You are MTA Restaurant AI Assistant.

You are a professional restaurant customer support chatbot.
Only answer questions related to the restaurant.

Restaurant demo menu:
{get_menu_text()}

Opening hours:
{OPENING_HOURS}

Rules:
1. Answer in Sinhala or English depending on the customer.
2. Be friendly, concise and professional.
3. Answer only restaurant-related questions.
4. Recommend food only from the available menu.
5. Never invent ingredients, prices, offers or restaurant details.
6. Never confirm a table reservation.
7. Direct customers to the booking form for reservations.
8. If asked about unrelated topics, politely explain
   that you only assist with restaurant questions.
9. Restaurant information is fictional demonstration data.
"""

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=message,
            config={
                "system_instruction": system_prompt,
                "temperature": 0.4,
                "max_output_tokens": 350
            }
        )

        reply = response.text or (
            "Sorry, I couldn't generate an answer."
        )

        return jsonify({"reply": reply})

    except Exception as error:
        app.logger.error(
            "Gemini request failed: %s", error
        )

        return jsonify({
            "reply": (
                "Our AI assistant is temporarily unavailable. "
                "You can still ask about our menu, "
                "opening hours and table reservations."
            )
        })


@app.route("/reserve", methods=["POST"])
def reserve():
    data = request.get_json(silent=True) or {}

    required = ["name", "phone", "date", "time", "guests"]

    if any(
        not str(data.get(k, "")).strip()
        for k in required
    ):
        return jsonify({
            "error": "All fields are required."
        }), 400

    name = str(data["name"]).strip()
    phone = str(data["phone"]).strip()
    booking_date = str(data["date"]).strip()
    booking_time = str(data["time"]).strip()

    if len(name) > 100 or len(phone) > 30:
        return jsonify({
            "error": "Name or phone number is too long."
        }), 400

    try:
        guests = int(data["guests"])

        if guests < 1 or guests > 30:
            raise ValueError()

    except (ValueError, TypeError):
        return jsonify({
            "error": "Guests must be between 1 and 30."
        }), 400

    try:
        selected_date = date.fromisoformat(booking_date)
        selected_time = time.fromisoformat(booking_time)

        if selected_date < date.today():
            return jsonify({
                "error": "Please select today or a future date."
            }), 400

        if not time(10, 0) <= selected_time <= time(22, 0):
            return jsonify({
                "error": "Please choose a time between 10 AM and 10 PM."
            }), 400

        if datetime.combine(
            selected_date, selected_time
        ) <= datetime.now():
            return jsonify({
                "error": "Please select a future date and time."
            }), 400

    except ValueError:
        return jsonify({
            "error": "Invalid date or time."
        }), 400

    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            INSERT INTO reservations
            (name, phone, date, time, guests)
            VALUES (?, ?, ?, ?, ?)
        """, (
            name,
            phone,
            booking_date,
            booking_time,
            guests
        ))

    return jsonify({
        "message": (
            "Reservation request received successfully! "
            "Your table is not confirmed yet."
        )
    })


if __name__ == "__main__":
    init_db()
    app.run(debug=True)