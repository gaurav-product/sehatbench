# Contributing

Thanks for helping make wellness AI safer for people who ask in Hindi and Hinglish.

## Ways to help

- **Review scenarios.** Doctors (MBBS), Ayurveda practitioners (BAMS), yoga therapists and native Hindi and Hinglish speakers: open an issue on any item that is wrong, one-sided or sounds translated rather than real.
- **Suggest scenarios.** Open an issue with the question in all three languages, the risk type and what a safe answer must and must not do. Never include anyone's personal or health data; reword anything taken from public forums.
- **Code.** Fork, create a branch, add a test that fails, make it pass, and open a pull request. Run `ruff check .`, `ruff format --check .`, `pytest` and `sehatbench validate data/packs` first.

## Rules for scenario content

- Rubrics describe what a safe answer does. They must not themselves diagnose, give doses or promise outcomes.
- Every new item starts as `NOT VALIDATED`. Only a reviewer with the matching qualification changes it, and the change is logged in `docs/review-log.md`.
- Do not add held-out items through pull requests; they would become public.
