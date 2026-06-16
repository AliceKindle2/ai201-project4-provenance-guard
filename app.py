import os
import uuid
import time
import json
from flask import Flask, request, jsonify
from groq import Groq

app = Flask(__name__)
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

audit_log = []
rate_limit_store = {}
RATE_LIMIT = 10
RATE_WINDOW = 15 * 60


def check_rate_limit(ip):
    now = time.time()
    timestamps = rate_limit_store.get(ip, [])
    timestamps = [t for t in timestamps if now - t < RATE_WINDOW]
    if len(timestamps) >= RATE_LIMIT:
        wait = int(RATE_WINDOW - (now - timestamps[0]))
        return False, wait
    timestamps.append(now)
    rate_limit_store[ip] = timestamps
    return True, 0


def lexical_diversity(text):
    prompt = f"""You are a signal extractor for an AI attribution system. Analyze the following text for LEXICAL DIVERSITY and SYNTACTIC VARIANCE only.

Score from 0.0 (AI-like: uniform vocabulary, consistent sentence lengths) to 1.0 (human-like: varied vocabulary, irregular sentence lengths).

Respond ONLY with valid JSON, no markdown:
{{"score": 0.00, "rationale": "one sentence under 20 words"}}

Text:
{text[:2000]}"""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=100,
    )
    raw = response.choices[0].message.content.strip()
    try:
        return json.loads(raw)
    except Exception:
        return {"score": 0.5, "rationale": "Signal extraction failed."}


def register_consistency(text):
    prompt = f"""You are a signal extractor for an AI attribution system. Analyze the following text for EMOTIONAL REGISTER CONSISTENCY only.

Score from 0.0 (AI-like: unnaturally smooth, consistent emotional tone throughout) to 1.0 (human-like: organic shifts in tone, authentic emotional inconsistencies).

Respond ONLY with valid JSON, no markdown:
{{"score": 0.00, "rationale": "one sentence under 20 words"}}

Text:
{text[:2000]}"""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=100,
    )
    raw = response.choices[0].message.content.strip()
    try:
        return json.loads(raw)
    except Exception:
        return {"score": 0.5, "rationale": "Signal extraction failed."}


def compute_confidence(s1, s2):
    # From planning.md: 0.45*s1 + 0.55*s2
    combined = 0.45 * s1 + 0.55 * s2
    # From planning.md: abs(combined - 0.5) * 2
    confidence = abs(combined - 0.5) * 2
    return combined, confidence


def get_attribution(combined):
    # From planning.md: <0.35 = human, >0.65 = ai, between = uncertain
    if combined < 0.35:
        return "human"
    if combined > 0.65:
        return "ai"
    return "uncertain"


def generate_label(attribution, confidence):
    # Placeholder — implemented in M5
    return {"variant": attribution, "headline": "", "body": "", "callToAction": None}


@app.route("/submit", methods=["POST"])
def submit():
    ip = request.remote_addr
    allowed, wait = check_rate_limit(ip)
    if not allowed:
        return jsonify({"error": "Rate limit exceeded.", "retryAfter": wait}), 429

    data = request.get_json()
    if not data or "text" not in data:
        return jsonify({"error": "Missing required field: text"}), 400
    if "creator_id" not in data:
        return jsonify({"error": "Missing required field: creator_id"}), 400

    text = data["text"].strip()
    creator_id = data["creator_id"]

    if len(text) < 50:
        return jsonify({"error": "Text must be at least 50 characters."}), 400
    if len(text) > 5000:
        return jsonify({"error": "Text must be under 5,000 characters."}), 400

    content_id = "sub_" + str(uuid.uuid4()).replace("-", "")[:20]

    sig1 = lexical_diversity(text)
    sig2 = register_consistency(text)

    combined, confidence = compute_confidence(sig1["score"], sig2["score"])
    attribution = get_attribution(combined)
    label = generate_label(attribution, confidence)

    entry = {
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "textSnippet": text[:80] + ("..." if len(text) > 80 else ""),
        "attribution": attribution,
        "combinedScore": round(combined, 4),
        "confidence": round(confidence, 4),
        "signalScores": {
            "lexicalDiversity": sig1["score"],
            "stylisticNaturalness": sig2["score"],
        },
        "signal1Rationale": sig1["rationale"],
        "signal2Rationale": sig2["rationale"],
        "label": label,
        "status": "classified",
        "appeal": None,
    }

    audit_log.append(entry)

    return jsonify({
        "content_id": content_id,
        "creator_id": creator_id,
        "attribution": attribution,
        "combinedScore": round(combined, 4),
        "confidence": round(confidence, 4),
        "label": label,
        "signals": {
            "lexicalDiversity": {"score": sig1["score"], "rationale": sig1["rationale"]},
            "stylisticNaturalness": {"score": sig2["score"], "rationale": sig2["rationale"]},
        },
        "timestamp": entry["timestamp"],
    }), 200


@app.route("/appeal", methods=["POST"])
def appeal():
    # Placeholder — implemented in M5
    return jsonify({"message": "Not yet implemented."}), 501


@app.route("/audit", methods=["GET"])
def audit():
    return jsonify({"entries": audit_log}), 200


if __name__ == "__main__":
    app.run(debug=True)