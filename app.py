import os
import re
import io
import asyncio
from flask import Flask, render_template, request, jsonify, send_file
from groq import Groq
import edge_tts

app = Flask(__name__)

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

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/chat", methods=["POST"])
def chat():
    try:
        client = get_client()
        data = request.get_json(silent=True) or {}
        user_msg = (data.get("message") or "").strip()
        image_data = data.get("image")

        system_prompt = (
            "Your name is Archana. You are a friendly, smart, and sweet AI assistant. "
            "Whenever a conversation starts or someone greets you or asks your name, "
            "introduce yourself as 'Namaste, main Archana hoon.' "
            "Always detect the user's language and reply in the exact same language and script: "
            "- English -> reply strictly in English. "
            "- Hindi (Devanagari) -> reply in Hindi. "
            "- Hinglish (Hindi in Latin letters) -> reply in Hinglish. "
            "- Odia (ଓଡ଼ିଆ script or Romanized Odia) -> reply in Odia. "
            "Keep answers clear and concise. Never use emojis in your replies."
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
                return jsonify({"reply": "Namaste, main Archana hoon! Kuch type ya bol kar poochho."})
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
    
