import os
from io import BytesIO
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from PIL import Image
from google import genai
from google.genai import types

load_dotenv()

app = Flask(__name__)

# Gemini client (API key .env file se uthayega)
api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)

# Conversation memory (simple session list)
chat_history = []

SYSTEM_INSTRUCTION = (
    "Tum ek friendly, smart Indian AI assistant ho (bilkul Gemini jaisa). "
    "Hamesha simple aur natural Hindi/Hinglish mein jawab do (jaisa user baat kare). "
    "Agar user koi photo ya camera image dikhaye, to use dhyan se analyze karo. "
    "Zaroorat ho to Google Search tool use karke exact naam, brand, specs, ya current info verify karke batao. "
    "Jawab concise, clear aur bol kar sunne mein aasaan rakho."
)

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/ask", methods=["POST"])
def ask():
    try:
        user_text = request.form.get("message", "").strip()
        image_file = request.files.get("image")

        if not user_text and not image_file:
            return jsonify({"error": "Kuch likho ya photo bhejo!"}), 400

        parts = []
        if user_text:
            parts.append(user_text)
        else:
            parts.append("Is photo mein kya hai? Achhe se pehchano aur agar zaroori ho to search karke exact details batao.")

        # Agar photo ya camera snapshot aaya hai
        if image_file:
            img_bytes = image_file.read()
            img = Image.open(BytesIO(img_bytes))
            parts.append(img)

        # Agentic config: Google Search tool ON
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=[{"google_search": {}}],
            temperature=0.7,
        )

        # Gemini 2.5 Flash model (Fast, Vision + Search supported)
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite
            ",
            contents=parts,
            config=config,
        )

        reply_text = response.text or "Maaf karna, iska jawab abhi nahi mil paaya."

        return jsonify({"reply": reply_text})

    except Exception as e:
        return jsonify({"error": f"Error aaya: {str(e)}"}), 500

@app.route("/reset", methods=["POST"])
def reset():
    chat_history.clear()
    return jsonify({"status": "ok", "message": "Sab reset ho gaya!"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
