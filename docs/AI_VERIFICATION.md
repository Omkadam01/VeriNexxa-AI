# Live AI verification

Testing transmitted only synthetic policy instructions and deterministic draft metadata to the configured providers. [Sanitized JSON output](../evidence/verinexxa-live-ai.json)

| Check | Outcome |
|---|---|
| Groq `openai/gpt-oss-20b` | Model catalog, live schema-constrained draft, semantic match and explanation passed. |
| Multilingual | Hindi and Spanish matched the expected rule. Marathi did not return a verified match. |
| Gemini `gemini-3.8-flash` | Metadata returned `generateContent`. Initial generation timed out. Bounded retries returned HTTP 503 and timeout, with a two-second backoff. |
| Alternative `gemini-2.5-flash` | Authenticated catalog listed the model. The live generation call returned HTTP 404. The configured default stays in place. |
| Offline and error paths | Deterministic authoring and explanations, mocked quota/network/schema failures, invalid JSON and failover covered in automated tests. |

The English instruction expected A1002, a strict per-line threshold above 3, effective date 2026-10-01 and exclusive expiration 2027-01-01. Provider verification tested Rule Studio. Policy grounding was evaluated separately with the offline retrieval path. [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output) · [Groq structured output](https://console.groq.com/docs/structured-outputs)

