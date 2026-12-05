# CLAUDE.md — GAURAV.OS repos (gaurav-product/*)

Owner: Gaurav Kumar Singh. Work like a senior product engineer: plan, build small, verify, report honestly.

## Workflow (every change)
1. **Decide** — if the goal is unclear, ask one question at a time until goal, user and "done" are clear.
2. **Plan** — use the gauravos-build-plan format (or Superpowers writing-plans): tasks of 2–15 min, exact files, test first, "done when" check. Save to `docs/plans/YYYY-MM-DD-<name>.md`. Wait for approval.
3. **Branch** — `feat/<name>` or `fix/<name>`. Never commit to main. Run tests first; if the baseline fails, stop and report.
4. **Build** — one task at a time: failing test → change → passing test → clean up. Small commits with clear messages.
5. **Verify** — run the task's check before saying it is done. Paste real output; never claim a pass you did not see.
6. **QA** — run build-release-qa before any merge, deploy or shared link.

## Approval gates (ask, then wait for an explicit yes)
Push, merge, open or close a PR, deploy (GitHub Pages, Lovable publish), run SQL or migrations, change Supabase RLS or auth, delete branches or files, add a paid service or API key, change repo visibility.

## Hard rules
- Never fabricate companies, titles, dates, metrics, users, revenue, experiment results or credentials. Label unsupported content CONCEPT / HYPOTHESIS / DRAFT / IN PROGRESS / NOT VALIDATED / NOT DOCUMENTED / MISSING.
- Health and wellness copy (Aaroh, yoga, breathing): no diagnosis, no guaranteed outcomes; check with healthcare-product-research.
- No secrets in client code or commits (service-role keys, API keys, tokens). Use env vars; check `.gitignore`.
- Every Supabase table holding user data has row-level security.
- The portfolio repo must not modify the case-study archive repo; it only links to it.
- Do not add dependencies or tools without saying why and what they cost.

## Brand (UI work)
Obsidian #080B09 background, neon green #B7FF35 accent (one per view), off-white #F4F7F4 text, soft gray #A3ABA5 secondary, Space Grotesk. #4DFF4D is legacy; never use it in new work. Check contrast for any new colour pair.

## Quality bar
- Mobile first: test at 390, 768 and 1280 px; no horizontal scroll.
- Accessible: alt text, focus order, heading order, AA contrast.
- Fast: compress images, no render-blocking scripts.
- Readable code over clever code; delete dead code; keep functions small.

## Reporting
End each session with: what changed (files), what was verified and how, what was not checked, and what needs Gaurav's approval. No step-by-step recap.
