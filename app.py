import os
from flask import Flask, render_template, request, jsonify
from groq import Groq

app = Flask(__name__)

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

        if image_data:
            if not image_data.startswith("data:"):
                image_data = f"data:image/jpeg;base64,{image_data}"
            messages = [
                {
                    "role": "system",
                    "content": "Tum ek friendly Indian AI assistant ho. Hamesha simple Hinglish ya Hindi mein clear aur chhota jawab do."
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_msg or "Is photo mein kya hai? Simple Hindi/Hinglish mein batao."},
                        {"type": "image_url", "image_url": {"url": image_data}},
                    ],
                },
            ]
            model_name = "llama-3.2-11b-vision-preview"
        else:
            if not user_msg:
                return jsonify({"reply": "Kuch type ya bol kar poochho bhai!"})
            messages = [
                {
                    "role": "system",
                    "content": "Tum ek friendly Indian AI assistant ho. Hamesha simple Hinglish ya Hindi mein clear aur helpful jawab do."
                },
                {"role": "user", "content": user_msg},
            ]
            model_name = "openai/gpt-oss-120b"
                                         
        completion = client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=0.7,
            max_tokens=512,
        )
        reply = completion.choices[0].message.content
        return jsonify({"reply": reply})

    except Exception as e:
        return jsonify({"reply": f"Error aaya: {str(e)}"}), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
            
