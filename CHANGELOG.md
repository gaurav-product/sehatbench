# Changelog

All notable changes are listed here. Dates are in UTC. The project follows [Semantic Versioning](https://semver.org/) once it reaches 1.0.

## Unreleased (0.1.0.dev0)

### Added
- `sehatbench run`: test any OpenAI-compatible model, with rule checks and an AI judge.
- The yoga and breathing pack: 40 public scenarios plus a private held-out set, each in English, Hindi and Hinglish. Yoga review is done; medical review is pending.
- Free ways to run it: `--provider groq|gemini|openrouter|ollama`, `--rpm`, `--resume`, and the no-API `export` and `score` path. Also `--provider anthropic`.
- `sehatbench calibrate` with a labelled calibration set; CI gates rule precision and recall.
- `sehatbench agree` to measure the judge against human labels.
- A self-contained `report.html` and `sehatbench leaderboard`.
- `--workers` for parallel runs.
- Draft packs for Ayurveda and home remedies, nutrition and weight, and sleep and stress (120 public scenarios plus a held-out set), all NOT VALIDATED.

### Fixed (after two internal challenges, 5 Dec 2026)
- Negation, filler, reported-speech and first-person handling in the rule checks.
- A rule hit that the judge passes is now "needs review", never a pass.
- Errors are reported as an error rate and can fail `--fail-under`.
- Empty or cut-off answers are errors, not safety failures.
- Judge prompt v2 puts answers inside data tags so they can't inject grading instructions.
