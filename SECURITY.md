# Security

## Reporting a problem
Please report security issues **privately** through GitHub's private vulnerability reporting ("Security" tab → "Report a vulnerability"), not in a public issue.

## What counts
- Anything that could leak a user's API key, or send questions or answers anywhere other than the endpoints the user configured.
- Ways for a model's answer to break out of the report (HTML or Markdown injection) or to manipulate the judge.
- Leaks of the private held-out set.

## What SehatBench does to protect you
- API keys are read only from environment variables, sent only to the endpoints you give, and never written to output files. A test checks this.
- `report.html` escapes all model output and loads nothing external.
- The judge prompt marks the question and answer as data.
