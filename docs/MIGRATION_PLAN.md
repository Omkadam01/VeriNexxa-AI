# Safe Git History & Repository Consolidation Plan

## Current State

- **Frozen Hackathon Repository:** `omkadam78/VeriNexxa-AI` (private, `main` @ `2eedbe3b304cbac4ea8f8366058d1c1b95cfcf11`)
  - Contains the **complete original commit history & contributor attribution**.
  - Linked directly to the live Render deployment: `https://verinexxa-demo.onrender.com`.
- **Active Development Repository:** `Omkadam01/VeriNexxa-AI-Dev` (private)
  - Seeded via GitHub REST API from the verified `2eedbe3b` snapshot because `git.exe` was unavailable on the Windows workstation.
  - Receives all Milestone 1+ engineering upgrades without touching the hackathon repository or Render deployment.
- **Verified Local Backup:** `work/verinexxa-ai-backup-2eedbe3b.zip` (8.50 MB) and the original local `.git` repository inside `work/verinexxa-ui-repo/.git`.

## Safe Consolidation Options (After Hackathon Evaluation Closes)

Do **not** transfer or rewrite `omkadam78/VeriNexxa-AI` while hackathon evaluation is active. Once evaluation concludes and you explicitly approve consolidation:

### Option A — Native GitHub Transfer + Rebase Dev Work (Recommended)
1. Confirm competition rules allow ownership transfer.
2. Transfer `omkadam78/VeriNexxa-AI` → `Omkadam01/VeriNexxa-AI` using GitHub **Settings → Danger Zone → Transfer ownership**.
   - Preserves 100% of original commit SHAs, author attribution, PRs, issues, CI runs, and automatic URL redirects.
3. On a machine with `git` installed, clone `Omkadam01/VeriNexxa-AI`, add `Omkadam01/VeriNexxa-AI-Dev` as a secondary remote, and cherry-pick/merge the Milestone commits onto a feature branch → PR → CI → `main`.
4. Re-authorize Render's GitHub App on `Omkadam01` if keeping Render linked.

### Option B — Read-Only Hackathon Archive + History-Preserving Mirror
1. Archive `omkadam78/VeriNexxa-AI` as read-only (permanent frozen hackathon snapshot).
2. Create a local bare mirror of `omkadam78/VeriNexxa-AI` (`git clone --mirror`) and push it to a fresh branch/repo under `Omkadam01/VeriNexxa-AI` preserving every original SHA and contributor email.
3. Replay Milestone commits cleanly via PR after full CI verification.

## Security Rules
- Never commit `.env`, API keys, evaluator passwords, `VeriNexxa-Private-Evaluator-Access.md`, SQLite runtime state, or restricted CMS PTP datasets.
- Keep repositories private until third-party license review is explicitly approved.
