# One-page summary

**The question.** When you ask an AI assistant "what was our revenue?", does it give the same answer your company would?

**Why it may not.** "Revenue" can mean several things. In this public Brazilian shopping data it could be 13.59 million, 15.84 million or 16.01 million, depending on whether delivery charges or payment records are counted. An assistant that is not told which to use has to guess, and may not say that it guessed.

**The idea being tested.** A *semantic layer* is a shared dictionary of business terms that software can use directly: each term has one agreed calculation. The project compares three assistants on the same 56 questions:

1. One working from the original, untidy data.
2. One working from cleaned data.
3. One that may only use the shared dictionary.

Some questions are straightforward, some vague, some use other words for the same thing, and some cannot be answered at all. For those last ones, the right response is to say so.

**Where it stands.** Everything needed to run the comparison is built and checked. **The comparison itself has not been run, so there is no result about which assistant does better.**

**What can be shown today.** When the company changes a definition (here: stop counting canceled orders as revenue), a report built on the dictionary updates from that one change. 2017 revenue goes from 6,155,806.98 to 6,108,492.27 BRL.

**What this will not prove.** It is one dataset, a small set of questions and one AI model at a time. The questions were chosen from things the dictionary covers, which helps the third assistant.
