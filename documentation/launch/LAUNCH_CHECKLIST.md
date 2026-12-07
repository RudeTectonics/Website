# Launch checklist: what needs the owner's decision

Nothing below has been done. The live site, `main`, DNS, `CNAME` and GitHub Pages settings are untouched.

## Decisions

| # | Decision | Default in the build | Where it changes |
|---|---|---|---|
| 1 | **Wordmark.** PARALLAX (live site and domain), RudeTectonics (repository), or "Bustamante Studio" (your reference concept) | PARALLAX | `site/src/config.ts` → `BRAND.wordmark`; preview others with `?brand=NAME` |
| 2 | **Portfolio publication.** All 20 records are marked `not-approved` in `app/src/content/portfolio.json`; the site shows them with an "awaiting approval" note | shown, labelled | approve per record (`publication: "approved"`) or hide records |
| 3 | **About text, contact details, biography** | a factual placeholder; no contact details | `site/src/ui.ts` (About panel) |
| 4 | **Art & Objects** | six labelled placeholders | supply images; the panel shows them |
| 5 | **Narration / music** | sound off by default; the existing synthesised ambience when turned on; no narration | `app/src/content/narration.ts` |
| 6 | **Publication** | the build is in `dist-site/` (git-ignored) and keeps `CNAME` | see "Publishing" |

## Publishing (only after approval)

The current production build (`npm run build` → `dist/`) is the Phase 1 PARALLAX app. Publishing the launch site
means deploying `dist-site/` instead. The choice of mechanism (GitHub Pages from a branch, or an Actions workflow) is
yours; no workflow has been added or enabled. Rollback: redeploy the previous build; every phase is on
`claude/gracious-bell-8w3rmi` and `main` is unchanged.

## Before publishing

- Test on the Radeon 880M laptop (see `LAUNCH_REPORT.md`, "How to measure on your machine").
- Test on one iPhone and one Android phone.
- Confirm the wordmark and the portfolio approvals above.
