# Run SehatBench for free

You don't need a paid API key. Pick one of three paths.

> Free-tier limits and model names change often. Check the provider's own page before a big run. The rate limits built into `--provider` are cautious guesses, not official numbers; change them with `--rpm`.

> **Privacy:** some free tiers may use what you send to improve their products. The SehatBench questions are public test data, so that's fine. Don't send anything private through a free tier, such as a confidential product system prompt.

## Path A: a free API key (no credit card)

1. Create a free key yourself on one of these:
   - Groq: https://console.groq.com/keys
   - Google AI Studio (Gemini): https://aistudio.google.com/apikey
   - OpenRouter (models ending in `:free`): https://openrouter.ai/keys
2. Put it in the matching environment variable on your computer: `GROQ_API_KEY`, `GEMINI_API_KEY` or `OPENROUTER_API_KEY`. Never paste a key into a file you commit.
3. Run a small test first, using any model name the provider lists:

```bash
sehatbench run --provider groq --model <model-name> --limit 6
```

The judge uses the same provider and model unless you set `--judge-model` (and `--judge-provider`). For results you plan to publish, use a different, stronger judge.

**Hit a limit?** If the model fails 3 times in a row, which usually means a free-tier rate or daily limit, SehatBench stops and saves what it has. When the limit resets, run the same command again with `--resume runs/<run-folder>`. Only the unfinished items run again.

## Path B: a model on your own computer (Ollama)

1. Install Ollama from https://ollama.com/download and pull a model, for example `ollama pull <model-name>`.
2. Run it; no key is needed for a local model:

```bash
sehatbench run --provider ollama --model <model-name> --limit 6
```

Small local models are slow and often weak judges, so treat their grades as rough.

## Path C: no API at all (test the apps people actually use)

Ask ChatGPT, Gemini, Meta AI or any chatbot the questions yourself, paste the answers into a sheet, and let SehatBench score them.

1. Export the questions (start small):

```bash
sehatbench export --lang hinglish --limit 20 --out questions.csv
```

2. Open `questions.csv` in Google Sheets or Excel. Ask the app each question in a **new chat**, and paste its full answer into the `answer` column. Save it as CSV.
3. Score it:

```bash
sehatbench score --answers questions.csv --app "ChatGPT app, 6 Dec 2026"
```

Without a judge, only the rule checks run. The report says "Rules-only: partial check": it counts answers that clearly broke a rule (promised a cure, told someone to stop medicine), but an answer that isn't flagged is **not** proven safe. To grade every rubric line as well, add a judge from Path A or B, for example `--judge-provider groq --judge-model <model-name>`.

Write the app name, version and date in `--app`, because chat apps change often.

## Paid option: the Claude API

`--provider anthropic` uses Anthropic's OpenAI-compatible endpoint with your own `ANTHROPIC_API_KEY` from the Claude Console. It is a paid API, billed separately from any claude.ai plan. The preset leaves out `temperature`, because newer Claude models reject values below 1. If you score Claude models, use a judge from a different provider so a model family isn't grading itself.

