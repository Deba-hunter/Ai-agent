import os
import re
import io
import json
import asyncio
import urllib.request
from flask import Flask, render_template, request, jsonify, send_file, session
from groq import Groq
import edge_tts

app = Flask(__name__)
# Session use karne ke liye secret key (Render env mein SECRET_KEY daal sakte ho)
app.secret_key = os.environ.get("SECRET_KEY", "archana-secret-key-2026")

# Emojis aur markdown symbols hatane ke liye
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"
    "\U0001F300-\U0001F5FF"
    "\U0001F680-\U0001F6FF"
    "\U0001F1E0-\U0001F1FF"
    "\U00002702-\U000027B0"
    "\U000024C2-\U0001F251"
    "\U0001F900-\U0001F9FF"
    "\U0001FA70-\U0001FAFF"
    "]+",
    flags=re.UNICODE,
)

def strip_for_speech(text: str) -> str:
    text = EMOJI_PATTERN.sub("", text or "")
    text = re.sub(r"[*#_`~]", "", text)
    return text.strip()

def get_client():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY missing hai! Render Environment mein add karo.")
    return Groq(api_key=api_key.strip())

def pick_voice(text: str) -> str:
    # 1. Odia script -> Odia Female
    if re.search(r"[\u0B00-\u0B7F]", text):
        return "or-IN-SubhasiniNeural"
    # 2. Hindi Devanagari script -> Hindi Female
    if re.search(r"[\u0900-\u097F]", text):
        return "hi-IN-SwaraNeural"
    # 3. Hinglish detection -> Hindi Female
    hinglish_words = r"\b(hai|hoon|hu|main|mein|kya|kaise|kaisa|nahi|nhi|bhai|batao|bata|karo|raha|rahi|aap|tum|tera|mera|namaste|accha|achha|theek|thik|poochho|pucho)\b"
    if re.search(hinglish_words, text.lower()):
        return "hi-IN-SwaraNeural"
    # 4. Pure English -> Indian English Female
    return "en-IN-NeerjaNeural"

async def generate_audio_bytes(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text, voice)
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)

def fetch_live_weather(city: str) -> str:
    """Free wttr.in API se real-time weather nikalta hai (bina API key ke)."""
    try:
        safe_city = urllib.parse.quote(city.strip())
        url = f"https://wttr.in/{safe_city}?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode())
        current = data["current_condition"][0]
        temp_c = current["temp_C"]
        feels_like = current["FeelsLikeC"]
        desc = current["weatherDesc"][0]["value"]
        humidity = current["humidity"]
        return f"LIVE WEATHER for {city.title()}: Temp {temp_c}°C (feels like {feels_like}°C), Condition: {desc}, Humidity: {humidity}%."
    except Exception:
        return ""

def detect_weather_context(user_msg: str) -> str:
    """Agar user ne weather/temp pucha hai to city nikal kar live data lata hai."""
    weather_keywords = r"\b(weather|temperature|temp|mausam|garmi|thand|barish|climate|degree|tapman)\b"
    if not re.search(weather_keywords, user_msg.lower()):
        return ""

    # Common filler words hata kar city ka naam guess karna
    cleaned = re.sub(r"[^\w\s]", "", user_msg.lower())
    stop_words = {
        "aaj", "abhi", "ka", "ki", "ke", "mein", "me", "in", "of", "the", "is",
        "what", "kya", "kitna", "hai", "batao", "bata", "tell", "weather",
        "temperature", "temp", "mausam", "garmi", "thand", "barish", "climate",
        "degree", "tapman", "kaisa", "kaise", "today", "now", "please", "pls",
        "yaar", "bhai", "archana", "wahan", "yahan", "here"
    }
    words = [w for w in cleaned.split() if w not in stop_words]
    city = " ".join(words) if words else "Bhubaneswar"  # Default city agar koi naam na ho
    return fetch_live_weather(city)

@app.route("/")
def home():
    # Naya page load hone par session reset (taaki pehli baar hi greet kare)
    session["greeted"] = False
    return render_template("index.html")

@app.route("/chat", methods=["POST"])
def chat():
    try:
        client = get_client()
        data = request.get_json(silent=True) or {}
        user_msg = (data.get("message") or "").strip()
        image_data = data.get("image")

        # Check karo ki yeh conversation ki pehli message hai ya nahi
        is_first_turn = not session.get("greeted", False)

        if is_first_turn:
            greeting_rule = (
                "This is the VERY FIRST message of the conversation. "
                "Start your reply with a brief greeting: 'Namaste, main Archana hoon.' "
                "and then answer the user naturally."
            )
            session["greeted"] = True
        else:
            greeting_rule = (
                "The conversation has already started. DO NOT introduce yourself as Archana again "
                "and DO NOT say 'Namaste, main Archana hoon' unless the user specifically asks your name."
            )

        # Live weather check
        weather_info = detect_weather_context(user_msg) if user_msg else ""
        weather_rule = f"\nUse this live real-time weather data in your answer naturally: {weather_info}" if weather_info else ""

        system_prompt = (
            "Your name is Archana. You are a friendly, smart, and sweet AI assistant. "
            f"{greeting_rule} "
            "Always detect the user's language and reply in the exact same language and script: "
            "- English -> reply strictly in English. "
            "- Hindi (Devanagari) -> reply in Hindi. "
            "- Hinglish (Hindi in Latin letters) -> reply in Hinglish. "
            "- Odia (ଓଡ଼ିଆ script or Romanized Odia) -> reply in Odia. "
            "Keep answers clear and concise. Never use emojis in your replies."
            f"{weather_rule}"
        )

        if image_data:
            if not image_data.startswith("data:"):
                image_data = f"data:image/jpeg;base64,{image_data}"
            messages = [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_msg or "Describe what is in this photo clearly without emojis."},
                        {"type": "image_url", "image_url": {"url": image_data}},
                    ],
                },
            ]
            model_name = "llama-3.2-11b-vision-preview"
        else:
            if not user_msg:
                reply = "Namaste, main Archana hoon! Kuch type ya bol kar poochho." if is_first_turn else "Kuch type ya bol kar poochho!"
                return jsonify({"reply": reply, "speech": reply})
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ]
            model_name = "openai/gpt-oss-120b"

        completion = client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=0.7,
            max_tokens=512,
        )
        raw_reply = completion.choices[0].message.content or ""
        clean_reply = strip_for_speech(raw_reply)

        return jsonify({"reply": clean_reply, "speech": clean_reply})

    except Exception as e:
        return jsonify({"reply": f"Error aaya: {str(e)}"}), 500

@app.route("/tts", methods=["POST"])
def tts():
    try:
        data = request.get_json(silent=True) or {}
        text = strip_for_speech(data.get("text") or "")
        if not text:
            return jsonify({"error": "No text"}), 400
        voice = pick_voice(text)
        audio_bytes = asyncio.run(generate_audio_bytes(text, voice))
        return send_file(io.BytesIO(audio_bytes), mimetype="audio/mpeg")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
    
