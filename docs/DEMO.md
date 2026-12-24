# Two-minute demo

**Before you start:** run Setup, Load data and dbt build. Part 2 also needs a key in `.env`, and question B01 run once beforehand so the answers replay instantly.

## 0:00 The problem (20 seconds)
Show the table at the top of the README. Say: "Revenue has at least three defensible answers in this data. Which one does an AI agent pick?"

## 0:20 Same question, three agents (50 seconds) — needs a model run
```powershell
.\.venv\Scripts\python.exe src\run_benchmark.py --ids B01
```
Question B01 is "What was our revenue in 2017?". The certified answer is 6,155,806.98 BRL. Read each agent's number and its stated definition aloud. **Say what actually appears; do not predict it.** Then say: "One question is an example, not a result."

## 1:10 Change the definition live (40 seconds)
```powershell
.\.venv\Scripts\python.exe src\definition_change.py
```
Say: "Finance decides canceled orders are not revenue." Point at the yearly table: 2017 moves from 6,155,806.98 to 6,108,492.27. "One definition changed, and the report and the metric tool both followed. No SQL was rewritten."

## 1:50 Close (10 seconds)
"The certified version is untouched, because the change ran on a copy. Questions, correct answers and scoring are all code in the repository."
