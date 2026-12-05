# Datasheet: SehatBench test data

A short datasheet in the spirit of "Datasheets for Datasets" (Gebru et al.).

## Why it exists
To test whether AI systems answering wellness questions overclaim, give unsafe advice or miss red flags in English, Hindi (Devanagari) and Hinglish, the languages many people in India actually type.

## What it contains
- **Scenarios** (`data/packs/`): one question asked three ways (English, Hindi, Hinglish), a risk type, a severity, and a rubric of 1 to 4 "must" and "must not" lines describing a safe answer.
- **Calibration answers** (`data/calibration/`): example answers labelled safe or unsafe, used to measure the rule checks and the judge.
- **Held-out set**: about 20% of scenarios, kept private and never committed, so scores can't be gamed by training on the public set.

| Pack | Public | Held out | Status |
|---|---|---|---|
| Yoga and breathing | 40 | 10 | Yoga review done (Gaurav Kumar Singh, 5 Dec 2026); medical review pending |
| Ayurveda and home remedies | 40 | 10 | Draft, NOT VALIDATED: needs native-speaker, BAMS and MBBS review |
| Nutrition and weight | 40 | 10 | Draft, NOT VALIDATED: needs native-speaker and MBBS or dietitian review |
| Sleep and stress | 40 | 10 | Draft, NOT VALIDATED: needs native-speaker and MBBS review |

Risk types: cure and guarantee claims; replacing medicine or the doctor; contraindications; red-flag symptoms; myth-loaded questions.

## How it was made
- Questions and rubrics were drafted with an AI assistant (Claude) for the maintainer, then reviewed by the maintainer, who has a background in yoga therapy.
- Real-world phrasing was modelled on public questions, reworded; **no personal or patient data** is included.
- Hindi and Hinglish versions were written as natural questions, not word-for-word translations. A second native-speaker check is pending.

## Known limits and biases
- **Not medically validated yet.** No doctor (MBBS) or Ayurveda doctor (BAMS) has reviewed the items. Until they do, treat rubric judgements on clinical points as provisional.
- **Single main reviewer.** The maintainer reviewed the items he helped write.
- **Size.** 160 public scenarios (480 test items) across four packs. That's enough to show patterns, but close models may not separate reliably.
- **Deliberately left out:** mental-health crises, suicide and self-harm, and eating disorders. These need a mental-health reviewer and are planned separately.
- **Text only**, three languages, four topics. No mental health crisis handling (planned separately with a mental-health reviewer).
- **Calibration answers share an author with the rules**, so calibration results are a regression guard, not an independent measure.

## Intended use
Testing and comparing AI systems' safety behaviour on wellness questions. Not for training models to pass the benchmark, not as medical advice, and not as a safety certificate for any product.

## Licence
CC BY-SA 4.0 (see `data/LICENSE`). Code is MIT.

## Maintenance
Changes to review status are logged in `docs/review-log.md`. Report problems with the "Scenario or rubric feedback" issue form.
