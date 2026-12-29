# VeriNexxa interface redesign

The workspace opens on current claim outcomes, prioritized findings, and recent reviewer activity. Claims, Policy, Risk, and Audit have peer navigation. Use **Rule tools** for authoring, quarter comparison, snapshot publication, rollback, performance evidence and data sources.

## Before and after

All captures use synthetic demonstration data.

| View | Before | After |
|---|---|---|
| Overview | [Previous dashboard](../evidence/ui-redesign/overview-before.png) | [Operations overview](../evidence/ui-redesign/overview-after.png) |
| Policy | [Chat-first layout](../evidence/ui-redesign/policy-before.png) | [Source comparison](../evidence/ui-redesign/policy-after.png) |
| Mobile | [Fixed icon rail](../evidence/ui-redesign/mobile-before.png) | [Responsive workspace](../evidence/ui-redesign/mobile-after.png) |

[Claims explorer](../evidence/ui-redesign/claims-after.png) · [Risk](../evidence/ui-redesign/risk-after.png) · [Audit](../evidence/ui-redesign/audit-after.png) · [Dark theme](../evidence/ui-redesign/dark-after.png)

## Screen audit and workflow map

| Screen | Change |
|---|---|
| Overview | Replaced the promotional hero, duplicate module cards, provider badges and historical metrics with links to current work. Prioritized rows open their exact audit finding. |
| Claims summary | Shows the selected batch and pinned generation. Fixture accuracy and historical source counts live in Rule tools. |
| Claim explorer | Combines batch selection, search, outcome filtering, pagination, finding timelines and both CSV exports. |
| Validate claims | Separates CSV upload, fixture validation and historical replay. A prepared Carrier cohort is available when configured. |
| Rule Studio | Shows proposal origin, contextual explanation, actual simulation output and explicit approval. |
| Rule registry | Displays loaded quarters and defaults comparison to distinct endpoints when multiple quarters exist. |
| Snapshot updates | Keeps publication and rollback with their generation and event history. |
| Performance evidence | Groups benchmark runs, download and fixture accuracy separately from operational counts. |
| Data sources | Shows provenance, historical scope, and the outstanding licensed PTP dependency. |
| Policy | Leads with service comparison and source passages. Library search, upload, and cited lookup open separately. |
| Risk | Displays min–max, interquartile ranges and medians from comparable cohorts. Supports equivalent tabular values, search, filters, upload and reset. |
| Audit | Pages the current queue and opens evidence and editing on demand. The export menu offers the complete queue as CSV or printable HTML. |

Preferences contain locale, theme, and the guided tour. The mobile drawer moves focus to its close button and returns focus on Escape. Tables scroll within their labeled container. Display labels use English, Hindi, Marathi, or Spanish. Source text, rule identifiers, medical codes, and provider responses retain their original wording.

## Verification

The Python suite passed all 52 tests with local PyArrow and the two official MUE archives. Package statement coverage rounded to 82%. [Python test log](../evidence/ui-redesign/python-tests.txt)

Chrome QA used the actual `platform_app` HTTP server in public mode with isolated synthetic operator state. It exercised 12 routes, 14 workflow groups, and 34 route/viewport combinations at 320, 390, 768, and 1440 pixels. The two HTTP errors recorded were deliberate tests of an invalid access token and temporary service unavailability. The run recorded zero uncaught JavaScript or unexpected HTTP errors. [Browser verification record](../evidence/ui-redesign/browser-results.json)

Across 22 representative foreground/background pairs in the two themes, the lowest calculated contrast was 5.86:1. [Contrast measurements](../evidence/ui-redesign/contrast.json)

To repeat the Chrome checks, run the app in public mode against a temporary state directory with a synthetic `CLAIMGUARD_ADMIN_TOKEN`. Use the same local token environment variable in the browser process. Node.js 22 or later and Chrome are required for the browser harness. Set `CHROME_BIN` when Chrome is installed outside the default Windows path.

```text
python -m claimguard.platform_app --port 8787 --mode public --state ../verinexxa-ui-test-state
node tests/browser_ui.cjs after http://127.0.0.1:8787/ ../verinexxa-ui-test-evidence
```

Live model calls were outside this UI audit. Provider selection, schema and failover behavior are covered by the existing suite, and the browser flow uses offline authoring. Historical data validation and deployment limitations are tracked in the [independent audit](INDEPENDENT_AUDIT.md).
