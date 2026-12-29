# VeriNexxa AI v1.0.0 — Cinematic Demo Video Storyboard (4:00)

> **Status:** Production-ready storyboard, timed narration, and SRT subtitles for review prior to final screen-recording/audio synthesis and GitHub Release asset upload.  
> **Target Length:** 4 minutes 00 seconds (`1920×1080`, 30 fps, H.264 MP4 + SRT).  
> **Audio:** Clean neutral voiceover + subtle original ambient instrumental bed (-22 dBFS ducked under narration).  
> **Branding:** Standalone **VeriNexxa AI** enterprise identity (no competition branding).

| Scene | Time | Visual / On-Screen Recording | Voiceover Summary |
|---|---|---|---|
| **1. Opening Hook** | `00:00–00:25` | Animated dark navy canvas → claim lines flowing through mismatched rule gates → VeriNexxa monogram reveal | Introduces scale & complexity of healthcare payment integrity: unbundling, unit overages, stale policies, manual audit bottlenecks. |
| **2. Meet VeriNexxa AI** | `00:25–00:50` | Crisp screen capture of `overview-after.png` (Light → Dark theme transition + 4-language selector) | Presents VeriNexxa AI v1.0.0: unified, offline-resilient, human-in-the-loop payment integrity platform. |
| **3. System Architecture** | `00:50–01:15` | Animated reveal of `docs/diagrams/architecture.png` layer by layer | Explains Python `ThreadingHTTPServer`, `AuthManager`, zero-external-DB SQLite WAL, and 512 MiB Docker efficiency. |
| **4. Claims Engine & Hot Reload** | `01:15–01:45` | Claims Intelligence walkthrough (`claims-after.png`): pinned quarter version, finding trace, atomic snapshot swap | Shows integer-keyed CSR indexing, vectorized MUE (`MAI 1–3`), modifier checks, and zero dropped/duplicate IDs during reload. |
| **5. Cross-Claim Pattern Detection** | `01:45–02:15` | Dedicated `#claims-patterns` tab: exact/near dupes, split billing, rolling frequency, provider outliers, legitimate explanations | Emphasizes review indicators vs. proof of fraud, plus suppression of documented repeat/distinct-site modifiers. |
| **6. Temporal Policy Intelligence** | `02:15–02:45` | Policy Intelligence screen + `as_of` retrieval, conflict indicator, verbatim citation check, abstention demo | Demonstrates strict effective/expiration date checks so future/expired policies never apply to historical claims. |
| **7. Analyst Queue & Feedback** | `02:45–03:10` | Audit Queue screen: search, disposition dropdown (`False Positive` / `Confirmed`), assignee, priority weights, FP KPI cards | Highlights `P95 = 28.4 ms` across 12,164 findings and real-time feedback analytics + formula-safe CSV export. |
| **8. Extended Rule Studio** | `03:10–03:35` | Rule Studio dry-run simulation (`rolling_frequency`, `modifier_required`) + circuit-breaker failover badge | Reinforces mandatory human approval — AI drafts never activate automatically; zero PHI sent to external LLMs. |
| **9. Verified Results & Closing** | `03:35–04:00` | Reveal `docs/diagrams/benchmarks.png` + `coverage.png` → dark closing card with repo & disclaimer | Summarizes `71 passed / 1 skipped` (`84%` coverage), 512 MiB Docker CI, honest limitations, and `github.com/Omkadam01/VeriNexxa-AI`. |
