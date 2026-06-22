import os
import uuid
import time
import json
from flask import Flask, request, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from groq import Groq

app = Flask(__name__)
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# Flask-Limiter: 10/minute, 100/day — see README for reasoning
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

audit_log = []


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
    # planning.md: 0.45*s1 + 0.55*s2
    combined = 0.45 * s1 + 0.55 * s2
    # planning.md: abs(combined - 0.5) * 2
    confidence = abs(combined - 0.5) * 2
    return combined, confidence


def get_attribution(combined):
    # planning.md: <0.35 human, >0.65 ai, between = uncertain
    if combined < 0.35:
        return "human"
    if combined > 0.65:
        return "ai"
    return "uncertain"


def generate_label(attribution, confidence):
    # Exact text from planning.md transparency label design section
    if attribution == "ai":
        return {
            "variant": "high_ai",
            "headline": "Likely AI-generated",
            "body": "This content shows strong signs of AI generation — our two checks both pointed the same direction.",
            "confidence_pct": round(confidence * 100),
        }
    if attribution == "human":
        return {
            "variant": "high_human",
            "headline": "Likely human-written",
            "body": "This content appears human-written — vocabulary and voice both feel distinctly personal.",
            "confidence_pct": round(confidence * 100),
        }
    return {
        "variant": "uncertain",
        "headline": "Uncertain",
        "body": "Our checks gave mixed signals. This could be human, AI, or a mix — we can't say confidently.",
        "confidence_pct": round(confidence * 100),
    }


def get_log():
    return list(reversed(audit_log))


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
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

    content_id = str(uuid.uuid4())

    sig1 = lexical_diversity(text)
    sig2 = register_consistency(text)

    combined, confidence = compute_confidence(sig1["score"], sig2["score"])
    attribution = get_attribution(combined)
    label = generate_label(attribution, confidence)

    entry = {
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "attribution": attribution,
        "confidence": round(confidence, 4),
        "llm_score": round(sig1["score"], 4),
        "signal_scores": {
            "lexicalDiversity": round(sig1["score"], 4),
            "registerConsistency": round(sig2["score"], 4),
        },
        "signal_rationales": {
            "lexicalDiversity": sig1["rationale"],
            "registerConsistency": sig2["rationale"],
        },
        "label": label,
        "status": "classified",
        "appeal": None,
    }
    audit_log.append(entry)

    # Response includes: attribution, confidence, both signal scores, label text
    return jsonify({
        "content_id": content_id,
        "creator_id": creator_id,
        "attribution": attribution,
        "confidence": round(confidence, 4),
        "combined_score": round(combined, 4),
        "label": label,
        "signals": {
            "lexicalDiversity": {
                "score": round(sig1["score"], 4),
                "rationale": sig1["rationale"],
            },
            "registerConsistency": {
                "score": round(sig2["score"], 4),
                "rationale": sig2["rationale"],
            },
        },
        "timestamp": entry["timestamp"],
        "status": "classified",
    }), 200


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json()
    if not data or "content_id" not in data:
        return jsonify({"error": "Missing required field: content_id"}), 400
    if "creator_reasoning" not in data:
        return jsonify({"error": "Missing required field: creator_reasoning"}), 400

    content_id = data["content_id"]
    creator_reasoning = data["creator_reasoning"].strip()

    if len(creator_reasoning) < 10:
        return jsonify({"error": "creator_reasoning must be at least 10 characters."}), 400

    entry = next((e for e in audit_log if e["content_id"] == content_id), None)
    if not entry:
        return jsonify({"error": f"No submission found with content_id: {content_id}"}), 404
    if entry["status"] == "under_review":
        return jsonify({"error": "An appeal is already under review for this submission."}), 409

    entry["status"] = "under_review"
    entry["appeal"] = {
        "creator_reasoning": creator_reasoning,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

    return jsonify({
        "content_id": content_id,
        "status": "under_review",
        "message": "Appeal received. Your submission is now under review.",
        "appeal_timestamp": entry["appeal"]["timestamp"],
    }), 200


@app.route("/log", methods=["GET"])
def log():
    return jsonify({"entries": get_log()}), 200


@app.route("/audit", methods=["GET"])
def audit():
    return jsonify({"entries": get_log()}), 200


if __name__ == "__main__":
    app.run(debug=True)