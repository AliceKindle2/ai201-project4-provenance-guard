## Provenance Guard - README.md 

# Provenance Guard

An AI attribution API that classifies text-based creative content as likely human-written, likely AI-generated, or uncertain, using two independent detection signals and a confidence-weighted transparency label.

---

## Content Submission Endpoint

**Endpoint:** `POST /submit`

**Required fields:** `text` (50–5,000 characters), `creator_id`

**Example response:**
```json
{
  "content_id": "3f7a2b1e-9c4d-4a2e-b1f3-8e6d2c1a0b5f",
  "creator_id": "test-user-1",
  "attribution": "ai",
  "confidence": 0.74,
  "llm_score": 0.81,
  "label": {
    "variant": "high_ai",
    "headline": "Likely AI-generated",
    "body": "This content shows strong signs of AI generation — our two checks both pointed the same direction.",
    "confidence_pct": 74
  },
  "signals": {
    "lexicalDiversity": { "score": 0.81, "rationale": "Uniform sentence structure and predictable vocabulary throughout." },
    "registerConsistency": { "score": 0.68, "rationale": "Emotional tone remains consistently neutral with no organic shifts." }
  },
  "timestamp": "2025-04-01T14:32:10Z",
  "status": "classified"
}
```

---

## Multi-Signal Detection Pipeline

The system uses two independent signals. Each is evaluated by a separate Groq API call so they can't influence each other.

**Signal 1 — Lexical Diversity**
Measures vocabulary range and sentence length variance. Human writers draw from personal reading histories and tend to mix short punchy sentences with longer ones, and use idiosyncratic word choices. AI models optimize for smooth, mid-probability token sequences, producing consistent sentence lengths and predictable vocabulary. This signal scores 0.0 (AI-like: uniform) to 1.0 (human-like: varied).

*What it misses:* Expert technical writers, academics, and minimalist stylists (think Hemingway) write with intentional control — low lexical variance by design. They get penalized for quality. It also fails on AI text explicitly prompted to "write messily."

**Signal 2 — Register Consistency**
Measures whether emotional tone shifts organically or stays unnaturally smooth. Human writing has micro-inconsistencies — a burst of frustration, an unexpected aside, a culturally-specific idiom. AI writing maintains a consistent register because it has no genuine emotional state to disrupt it. Scores 0.0 (AI-like: smooth) to 1.0 (human-like: organic shifts).

*What it misses:* Formal genres where emotional suppression is intentional (legal briefs, grant proposals). Non-native English writers whose idiom choices seem atypical for reasons unrelated to AI generation.

Both signal scores are returned individually in every API response alongside the combined score, so the contribution of each signal is always visible.

---

## Confidence Scoring with Uncertainty

Signals are combined as:

```
combined = 0.45 * signal1 + 0.55 * signal2
confidence = abs(combined - 0.5) * 2
```

Signal 2 gets a slightly higher weight (0.55) because register consistency is a harder property to fake and tends to be more stable across content types.

The confidence formula maps distance from the 0.5 decision boundary to a 0–1 confidence value. A combined score of exactly 0.5 produces 0% confidence (maximally uncertain). A combined score of 0.0 or 1.0 produces 100% confidence.

**Thresholds:**
- Combined score < 0.35 → `human`
- Combined score > 0.65 → `ai`
- Between 0.35 and 0.65 → `uncertain`

**Validation:** The scoring was tested on four deliberate inputs — a clearly AI corporate paragraph, a casual human ramen review, a formal academic excerpt, and a lightly edited AI blog post. The corporate paragraph scored high AI (both signals below 0.35), the ramen review scored high human (both signals above 0.65), and the two borderline cases landed in the uncertain band as expected. When signals disagreed on a case, the rationales were inspected individually to understand which signal was responding to what property.

---

## Transparency Label

The label returned by `/submit` changes based on the confidence score and attribution result. Three variants:

**Variant 1 — High AI** (combined score > 0.65)
```
Headline: Likely AI-generated
Body: This content shows strong signs of AI generation — our two checks both
      pointed the same direction.
Confidence: 74%
```

**Variant 2 — High Human** (combined score < 0.35)
```
Headline: Likely human-written
Body: This content appears human-written — vocabulary and voice both feel
      distinctly personal.
Confidence: 82%
```

**Variant 3 — Uncertain** (combined score between 0.35 and 0.65)
```
Headline: Uncertain
Body: Our checks gave mixed signals. This could be human, AI, or a mix —
      we can't say confidently.
Confidence: 18%
```

Labels use plain language throughout — no classifier scores, logit values, or technical terminology. A non-technical reader sees only the headline, a plain-English explanation, and the confidence percentage.

---

## Appeals Workflow

**Endpoint:** `POST /appeal`

**Required fields:** `content_id`, `creator_reasoning` (minimum 10 characters)

Any creator can contest a classification by submitting their content ID and a written explanation. The system immediately flips the entry's status to `under_review` and stores the appeal reason with a timestamp. No automated re-classification occurs.

**Example request:**
```json
{
  "content_id": "3f7a2b1e-9c4d-4a2e-b1f3-8e6d2c1a0b5f",
  "creator_reasoning": "This is entirely my own writing. My controlled academic voice is a stylistic choice, not an AI artifact."
}
```

**Example response:**
```json
{
  "content_id": "3f7a2b1e-9c4d-4a2e-b1f3-8e6d2c1a0b5f",
  "status": "under_review",
  "message": "Appeal received. Your submission is now under review.",
  "appeal_timestamp": "2025-04-01T15:10:22Z"
}
```

The audit log entry for the original submission is updated in place — a human reviewer sees the original two signal scores, the label that was shown, and the creator's full reasoning side by side in the same log entry.

---

## Rate Limiting

**Limit:** 10 requests per minute, 100 requests per day (per IP address)

**Reasoning:** A writer submitting their own creative work would rarely need more than a few submissions in a short window — even someone iterating through multiple drafts would be unlikely to exceed 10 per minute. The per-day limit of 100 allows serious use across an entire workday while making automated flooding expensive. The per-minute limit is the primary abuse protection; the per-day limit catches slow-drip scripts that stay under the per-minute ceiling. A 429 response is returned when either limit is hit.

These limits are implemented using Flask-Limiter with in-memory storage (`storage_uri="memory://"`).

---

## Audit Log

**Endpoint:** `GET /log`

Every submission writes a structured JSON entry to the in-memory audit log. Every appeal updates the original entry in place. The log returns entries newest-first.

**Entry structure:**
```json
{
  "content_id": "3f7a2b1e-9c4d-4a2e-b1f3-8e6d2c1a0b5f",
  "creator_id": "test-user-1",
  "timestamp": "2025-04-01T14:32:10Z",
  "attribution": "ai",
  "confidence": 0.74,
  "llm_score": 0.81,
  "signal_scores": {
    "lexicalDiversity": 0.81,
    "registerConsistency": 0.68
  },
  "signal_rationales": {
    "lexicalDiversity": "Uniform sentence structure and predictable vocabulary throughout.",
    "registerConsistency": "Emotional tone remains consistently neutral with no organic shifts."
  },
  "label": { "variant": "high_ai", "headline": "Likely AI-generated", "body": "...", "confidence_pct": 74 },
  "status": "under_review",
  "appeal": {
    "creator_reasoning": "This is my own writing.",
    "timestamp": "2025-04-01T15:10:22Z"
  }
}
```

---

## Known Limitations

**Controlled literary voice gets misclassified as AI.** The lexical diversity signal penalizes writing with intentionally low variance — minimalist prose, formal essays, and poetry that relies on repetition (anaphora, refrains) will produce low Signal 1 scores regardless of whether a human wrote them. This is a direct property of the signal: it can't distinguish between "uniform because a model smoothed it" and "uniform because the author chose restraint." A poet writing in the style of Mary Oliver or a student writing in a strict academic register is likely to get flagged.

**Non-native English writers are disadvantaged by Signal 2.** Register consistency scores idiom naturalness against implicitly native-English norms. A non-native writer whose phrasing feels "off" in genre-specific ways may produce a low register consistency score not because their writing is AI-generated, but because their idioms don't match the patterns the model associates with organic human voice.

---

## Spec Reflection

**Where the spec helped:** The planning.md requirement to define thresholds before writing code forced an explicit decision about where "uncertain" begins and ends. Having `< 0.35 = human`, `> 0.65 = ai`, `between = uncertain` written down before implementation meant the `get_attribution()` function was a direct translation, not a guess. It also made it easy to check later whether the scoring was behaving as specified.

**Where implementation diverged:** The planning.md specified combining signals as `0.45*s1 + 0.55*s1` — a typo that would have made Signal 2 irrelevant (it adds s1 twice). The implementation corrects this to `0.45*s1 + 0.55*s2`. The weighting split was also adjusted slightly from equal weighting: Signal 2 (register consistency) gets the higher weight because it proved harder to game in testing and more stable across content types than lexical diversity alone.

---

## AI Usage

**Instance 1 — Flask app skeleton and first signal function**
I provided the architecture diagram and detection signals spec from planning.md and asked Claude to generate a Flask app skeleton with a `POST /submit` route and a `lexical_diversity()` function that calls Groq and returns a JSON object with a score and rationale. The output was structurally correct but used `submissionId` as the response field name instead of `content_id` as the spec required. I caught this by comparing the generated response shape against the planning.md API contract and renamed the field manually. I also removed a hardcoded "ping" smoke-test shortcut the AI added that would have bypassed validation for short inputs.

**Instance 2 — Label generation function and appeal endpoint**
I provided the transparency label variants and appeals workflow sections from planning.md and asked Claude to generate a `generate_label()` function and a `POST /appeal` endpoint. The label function was correct — the three variant bodies matched the exact text from the spec. The appeal endpoint had a logic gap: it returned a 200 even when the `creator_reasoning` field was missing entirely, only checking that `content_id` was present. I added the missing field validation and a minimum length check (10 characters) before merging it, since an empty appeal reason would give a human reviewer nothing to work with.


Loom Link: https://www.loom.com/share/ebbb3bc9430f4650acfbd25f8dbdcffe