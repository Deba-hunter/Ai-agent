import os
import re
from flask import Flask, render_template, request, jsonify
from groq import Groq

app = Flask(__name__)

# Emojis aur markdown symbols hatane ke liye helper function
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U00002702-\U000027B0"
    "\U000024C2-\U0001F251"
    "\U0001F900-\U0001F9FF"  # supplemental symbols
    "\U0001FA70-\U0001FAFF"  # extended-A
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

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/chat", methods=["POST"])
def chat():
    try:
        client = get_client()
        data = request.get_json(silent=True) or {}
        user_msg = (data.get("message") or "").strip()
        image_data = data.get("image")  # base64 data URL

        system_prompt = (
            "Your name is Archana. You are a friendly, smart, and sweet AI assistant. "
            "Whenever a conversation starts or someone greets you or asks your name, "
            "introduce yourself as 'Namaste, main Archana hoon.' "
            "Always detect the user's language and reply in the exact same language and script: "
            "- If the user writes or speaks in English, reply strictly in English. "
            "- If the user writes or speaks in Hindi (Devanagari), reply in Hindi. "
            "- If the user writes or speaks in Hinglish (Hindi in Latin letters), reply in Hinglish. "
            "- If the user writes or speaks in Odia (ଓଡ଼ିଆ script or Romanized Odia), reply in Odia. "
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
                        {
                            "type": "text",
                            "text": user_msg or "Describe what is in this photo clearly without emojis.",
                        },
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

        return jsonify({
            "reply": clean_reply,
            "speech": clean_reply
        })

    except Exception as e:
        return jsonify({"reply": f"Error aaya: {str(e)}"}), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
    
