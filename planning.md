# Provenance Guard - Planning.md

## Questions

**Detection Signals**: Two signals are used. Lexical diversity measures vocabulary range and sentence length variance, outputting a 0–1 score (0 = AI-like uniform, 1 = human-like varied). Register consistency measures whether emotional tone stays unnaturally smooth throughout, also outputting a 0–1 score (0 = AI-like smooth, 1 = human-like with organic shifts). Combined as `0.45*s1 + 0.55*s2`. Confidence is calculated as `abs(combined - 0.5) * 2`.

Signal 1 misses: minimalist or academic writers whose controlled style produces low variance by choice, not because of AI generation.
Signal 2 misses: formal genres where emotional suppression is intentional, and non-native English writers whose idioms read as atypical.

**Uncertainty Representation**: A confidence score of 0.6 means the system leans toward AI but isn't sure — confidence is only 20% away from maximum uncertainty. Thresholds: combined score below 0.35 = human, above 0.65 = AI, between 0.35 and 0.65 = uncertain. A score of exactly 0.5 produces 0% confidence (maximally uncertain). A score of 0.0 or 1.0 produces 100% confidence.

**Transparency Label Design**:

High AI (combined > 0.65):
> Headline: "Likely AI-generated"
> Body: "This content shows strong signs of AI generation — our two checks both pointed the same direction."

High Human (combined < 0.35):
> Headline: "Likely human-written"
> Body: "This content appears human-written — vocabulary and voice both feel distinctly personal."

Uncertain (combined 0.35–0.65):
> Headline: "Uncertain"
> Body: "Our checks gave mixed signals. This could be human, AI, or a mix — we can't say confidently."

**Appeals Workflow**: Any creator can appeal by submitting their content_id and a written reason (creator_reasoning). The system immediately flips status to under_review and logs the reason with a timestamp. No automated re-classification occurs. A reviewer sees the original two signal scores, the label that was shown, and the creator's full appeal text side by side in the same log entry.

**Anticipated Edge Cases**:
1. A minimalist poem with repetitive simple vocabulary (anaphora, refrains) will score as AI because low lexical variance is the signal for AI output — the signal can't distinguish intentional restraint from model smoothing.
2. A non-native English writer whose phrasing feels atypical will get flagged by Signal 2 even though the writing is entirely their own, because the model scores idiom naturalness against implicitly native-English norms.

## Architecture

```
POST /submit → rate limiter → signal 1 (lexical) → signal 2 (register)
            → confidence scorer → label generator → audit log → response

POST /appeal → find entry → update status → audit log → response
```

Submission flow runs two independent Groq calls, combines scores into a confidence value, selects one of three label variants, and writes a structured JSON entry to the audit log before returning. Appeal flow looks up the original entry by content_id, flips its status to under_review, appends the creator's reasoning and a timestamp, and logs the update — no reclassification happens automatically.

## AI Tool Plan

### M3 (Submission Endpoint + First Signal)

Provide the architecture diagram and the detection signals spec. Ask for a Flask app skeleton with a `POST /submit` route and a `lexical_diversity()` function that calls Groq and returns `{"score": 0.0–1.0, "rationale": "string"}`. Verify by passing three inputs manually — a known AI paragraph, a known human paragraph, and something ambiguous — and checking that scores differ meaningfully before wiring the function into the route.

### M4 (Second Signal + Confidence Scoring)

Provide the detection signals spec, the uncertainty thresholds, and the diagram. Ask for a `register_consistency()` function with the same return shape and a `compute_confidence()` function implementing `0.45*s1 + 0.55*s2` and `abs(combined - 0.5) * 2`. Check that clearly AI and clearly human text produce scores on opposite ends, and that ambiguous inputs land in the 0.35–0.65 uncertain band.

### M5 (Production Layer)

Provide the label variants spec, the appeals workflow spec, and the diagram. Ask for a `generate_label()` function covering all three variants using the exact body text from this spec, and a `POST /appeal` endpoint that accepts `content_id` and `creator_reasoning`, updates status, and logs the appeal. Verify all three label variants are reachable and that an appeal updates status to under_review with reasoning stored.