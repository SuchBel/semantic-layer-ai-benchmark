# Same question, three answers

A benchmark for how much a semantic layer changes the accuracy, consistency and honesty of AI analytics agents, on the public Olist Brazilian e-commerce data.

> **Status: the benchmark has not been run yet.** The pipeline, semantic layer, questions, agents and scorer are built and tested without a model. No accuracy figure for any agent exists yet.

## The problem

The same KPI name often means different things in different dashboards. An AI agent makes this worse, because it acts on whichever definition it happens to find. In this dataset:

| Term | Defensible answers |
|---|---|
| Revenue (BRL) | 13.59M item price, 15.84M with freight, 16.01M payments |
| Customers | 99,441 `customer_id`, 96,096 `customer_unique_id` |
| Orders | 99,441 all, 98,207 without canceled and unavailable, 96,478 delivered |
| Late delivery rate | 6.77% by date, 8.11% by timestamp, 9.04% seller shipped late |

Full profile: [docs/data_profile.md](docs/data_profile.md).

Published work reports accuracy gaps between raw text-to-SQL and governed definitions. These are mostly vendor or early-stage results, so read them as a direction, not as expected numbers for this project.

| Source | Reported result |
|---|---|
| [dbt Labs, 2026](https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026) (vendor) | On its modeled project, 84-90% for text-to-SQL and 98-100% through the semantic layer |
| [Semantic layer paired benchmark, arXiv 2604.25149](https://arxiv.org/abs/2604.25149) | 100 questions; about 46-51% without and 68-69% with a semantic document (not a query engine) |
| [Spider 2.0](https://arxiv.org/abs/2411.07763) | On enterprise tasks a 2024 agent solved 21.3%, against 91.2% on the older Spider 1.0 |

This project adds three things: ambiguous questions, run-to-run consistency, and a governed definition change.

## How it works

```mermaid
flowchart LR
    CSV[Olist CSVs] --> RAW[(DuckDB raw)]
    RAW --> MARTS[(dbt marts)]
    MARTS --> SL[MetricFlow semantic layer<br/>+ catalog.yml]
    Q[56 questions] --> A[Agent A<br/>SQL on raw]
    Q --> B[Agent B<br/>SQL on marts]
    Q --> C[Agent C<br/>metric tools only]
    RAW --> A
    MARTS --> B
    SL --> C
    A --> S[Scorer<br/>code, no LLM]
    B --> S
    C --> S
```

- **Agents.** All return `{answer, definition_used, assumptions, confidence}`. A and B write one `SELECT`. C can only call `list_metrics`, `describe_metric`, `query_metric` and `decline`.
- **Questions.** 18 clear, 14 ambiguous, 12 synonym, 12 unanswerable, in [questions.yaml](questions.yaml). The 44 numeric answers come from hand-written SQL on the raw tables and match the semantic layer.
- **SQL safety.** One `SELECT` only, read-only connection, no file or network access, 200-row limit, 30-second timeout.
- **Scoring.** Numbers within a stated tolerance; declines on unanswerable questions; for ambiguous ones, whether a definition was stated and whether it was the certified one.

## Results

Not run yet. After a run, `python src/build_report.py` writes `reports/results.md` with charts and Wilson 95% intervals.

| Measure | A: raw SQL | B: marts SQL | C: semantic layer |
|---|---|---|---|
| Accuracy | not run | not run | not run |
| Run-to-run consistency | not run | not run | not run |
| Confident and wrong | not run | not run | not run |
| Ambiguity handling | not run | not run | not run |
| Correct declines | not run | not run | not run |

## Definition-change test

Revenue is changed to exclude canceled orders (`revenue_net` version 1 to 2) in a throwaway copy of the layer.

| Order year | Version 1 (BRL) | Version 2 (BRL) |
|---|---|---|
| 2016 | 49,785.92 | 46,733.75 |
| 2017 | 6,155,806.98 | 6,108,492.27 |
| 2018 | 7,386,050.80 | 7,341,182.41 |

The SQL report and the semantic layer's query tool moved together, and 10 of 11 revenue questions got a new number ([details](reports/definition_change.md)). **The agent half of this test has not been run**, so nothing is shown yet about agents A, B or C.

## Error analysis

Not run yet. The report will label wrong answers by cause (wrong join, metric definition, filter, grain, unit or rounding, refusal failure, other) and show five worked examples. Only definition, unit and refusal causes are labeled automatically; the rest need review by hand.

## Decisions and tradeoffs

| Decision | Why | Cost |
|---|---|---|
| dbt MetricFlow, not a custom compiler | An established engine writes the SQL | Synonyms and defaults need a separate `catalog.yml` |
| Marts clean data but choose no definition | B and C differ by the semantic layer, not by tidier data | B has to choose a definition each time |
| Each SQL agent gets its own database file | A cannot see marts, B cannot see raw | Two extra local files |
| The harness reads the number from the query result | No transcription errors, same rule for all three | Does not measure how a model reports a number |
| C gets the metric list in its prompt | Usually one request per question | C's prompt is longer |
| One retry after a failed query, for every agent | Same chance for each | Does not measure long self-correction |
| Ambiguity reported as two rates | A and B never see the certified defaults | Keyword rules judge the stated definition |
| Definition change applied to a copy | Version 1 gold answers stay valid; safe to run live | The repo itself stays on version 1 |

## Limits

- No model run yet.
- 56 questions give wide confidence intervals.
- Questions only cover what the semantic layer models, which favors C.
- Gold SQL and the semantic layer were written by the same process and share definitions. Their agreement catches SQL and join errors, not a wrong definition.
- Two review-score definitions give the same number (question B14).
- Background figures are mostly vendor or early-stage.
- Olist is a popular dataset, so models may have seen analyses of it.
- Results will depend on the model and settings used.

## Run it in VS Code

Needs Windows, Python 3.12 and Git.

1. Download the [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (Kaggle login), create a `data/raw/` folder in the project, and put the 9 CSV files in it.
2. Open this folder in VS Code and accept the recommended extensions.
3. Run **Terminal > Run Task > 1. Setup**.
4. Run **Python: Select Interpreter** and pick `.venv`.
5. Run tasks **2. Load data** and **3. dbt build**, then **Definition-change test**.
6. For the benchmark, copy `.env.example` to `.env` and add an API key for any OpenAI-compatible service. Run **4. Run benchmark**, then **5. Build report**.

From a terminal:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
```

Tests need no model: `.venv\Scripts\python.exe -m pytest`.

The default provider is Groq with `openai/gpt-oss-120b`. Its free plan limits requests per day, so a full run takes several days; the harness resumes where it stopped.

## Data license

Olist Brazilian E-Commerce Public Dataset, by Olist, on Kaggle. It is reported as CC BY-NC-SA 4.0 (non-commercial, share-alike). The data is not included in this repository.
