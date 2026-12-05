# GAURAV.OS repo safety kit: setup (about 10 minutes per repo)

Copy everything in this kit into the root of each gaurav-product repo:
CLAUDE.md, .claude/, .github/workflows/. Commit on a branch, open a PR, merge.

## 1. Safety hooks (Claude Code)
- Works automatically once `.claude/settings.json` and `.claude/hooks/guard.py` are in the repo.
- Needs `python3`. If you run Claude Code in Windows PowerShell instead of WSL Ubuntu,
  change `python3` to `python` in `.claude/settings.json`.
- Blocks: pushing to main, force-push, broad `rm -rf`, `git clean -fd`, staging `.env`,
  committing or writing secret keys, DROP/TRUNCATE SQL.
- Asks you first: any push, PR create/merge/close, merge, branch delete, deploys,
  Supabase DB changes, new dependencies, repo visibility or secrets changes, writing `.env`.
- Test it: in Claude Code, ask "push this to main". It should refuse.

## 2. Claude PR review + @claude (GitHub Actions)
1. In your terminal run `claude setup-token` and copy the token (uses your Claude Pro plan,
   no API bill).
2. GitHub repo > Settings > Secrets and variables > Actions > New repository secret:
   name `CLAUDE_CODE_OAUTH_TOKEN`, paste the token.
3. Install the Claude GitHub app on the repo: in Claude Code run `/install-github-app`
   (you must be repo admin), or install it from github.com/apps/claude.
4. Settings > Actions > General: turn on "Require approval for all external contributors".
5. Open a test PR: Claude should post a review comment within a few minutes.

Reviews count against your Claude Pro usage limits. If they eat too much, delete
`claude-review.yml` and keep only `claude.yml` (runs only when you write @claude).

Optional, costs API money: Anthropic's separate security-review action
(anthropics/claude-code-security-review) needs a paid API key. The PR review above
already checks secrets and row-level security, so skip it unless you need more.
