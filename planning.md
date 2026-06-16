# Provence Guard - Planning.md

## Questions

**Dectection Signals**: There are two signals used, lexical diversity to measure vocabulary range and sentence length, outting a score of 0-1 and register consistency measures whether emotional tone stays unnaturally smooth, also outting a score of 0-1. Combiend together as 0.45*s1 + 0.55*s1, confidence is calcuted by abs(combined - 0.5) *2.

**Uncertainty representation**: Getting a confidence score of 0.6 means the system thinks the piece of text is AI uncertain. Anything below 0.35 is human, above 0.65 is Ai, meaning that everything in between is AI. 


**Transparency label design**: High AI: "This content shows strong signs of AI generation — our two checks both pointed the same direction." 
High human: "This content appears human-written — vocabulary and voice both feel distinctly personal." 
Uncertain: "Our checks gave mixed signals. This could be human, AI, or a mix — we can't say confidently."


**Appeals workflow**: Any creator can appeal by submitting their submission ID and a written reason. The system immediately flips status to under_review and logs the reason with a timestamp. A reviewer sees the original two signal scores, the label that was shown, and the creator's full appeal text side by side.


**Anticipated edge cases**: A minimalist poem with repetitive simple vocabulary will score as AI because low lexical variance looks like a model's output. A non-native English writer whose phrasing feels "off" in ways that mimic AI register smoothness will get flagged even though the writing is entirely their own.

## Architecture 

POST /submit → rate limiter → signal 1 (lexical) → signal 2 (register)
            → confidence scorer → label generator → audit log → response

POST /appeal → find entry → update status → audit log → response

Submission flow runs two independent Groq calls, combines scores into a confidence value, a label for the passage, and writes a log before returning. Appeal folow looks up the original entry by submission ID, flips its status to under_review, appends the creator's reason, and logs the update, no reclassification happens automatically. 

## AI Tool Plan

### M3 (Submission Endpoint + First Signal)

Provide the diagram and the detection signals spec. Ask for a Flask app skeleton with a POST /submit route and a lexical_diversity() function that calls Groq and returns a 0–1 score. Verify by passing three inputs manually — a known AI paragraph, a known human paragraph, and something ambiguous — and checking that scores differ meaningfully before wiring the function into the route.

### M4 (Second Signal + Confidence Scoring)

Provide the detection signals spec, the uncertainty thresholds, and the diagram. Ask for a register_consistency() function and a compute_confidence() function that combines both scores and maps them to a confidence value. Check that clearly AI text and clearly human text produce scores on opposite ends, and that the combined confidence is low (near 0) for ambiguous inputs.

### M5 (Production Layer)

Provide the label variants spec, the appeals workflow spec, and the diagram. Ask for a generate_label() function covering all three variants and a POST /appeal endpoint. Verify by hitting the endpoint with scores that should trigger each label variant, confirming all three are reachable, then submitting a test appeal and checking that the audit log entry shows under_review and stores the reason.