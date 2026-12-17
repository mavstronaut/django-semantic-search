# Search evaluation

Reproduce with:

```bash
python manage.py evaluate --baseline --sweep 0.5,0.55,0.58,0.6,0.62,0.65 --show-misses
```

`--baseline` needs `pip install -r requirements-eval.txt` (spaCy and its medium English model).
The command indexes the corpus inside a transaction and rolls it back, so it never leaves
documents in your database.

## The test set

- **Corpus:** 12 chapters of a member handbook for Tidewater Makerspace, a fictional community
  workshop (about 5,100 words, 60 chunks). Everything in it is invented for this demo.
- **Questions:** 40 hand-labelled questions in `queries.jsonl`, each tagged with the chapter that
  answers it:
  - 16 **paraphrase** questions that share almost no words with their answer
    ("can i take a drill home for the weekend" → Tool Checkout and Lending)
  - 10 **keyword** questions that hinge on an exact code or name ("how far ahead is form cl-4 due")
  - 8 **mixed** questions with ordinary word overlap
  - 6 **unanswerable** questions the handbook doesn't cover but that sound like it might
    ("is there a welding area for steel projects"), where the right answer is no results

## Results

Defaults: hybrid search, similarity cut-off 0.58, keyword rank cut-off 0.05.

| Method | Hit@1 | Hit@3 | MRR@10 | Paraphrase Hit@3 | Keyword Hit@3 | Mixed Hit@3 | Unanswerable: returned nothing |
|---|---|---|---|---|---|---|---|
| spaCy word vectors (original prototype) | 38% | 56% | 0.54 | 56% | 50% | 62% | 0% |
| Keyword: Postgres full-text | 59% | 74% | 0.67 | 44% | 100% | 100% | 17% |
| Semantic: bge-small + pgvector | 79% | 94% | 0.87 | 94% | 90% | 100% | 17% |
| **Hybrid: reciprocal rank fusion** | **85%** | **97%** | **0.91** | 94% | 100% | 100% | 17% |

Hit@k: share of answerable questions with the right chapter in the top k results.
MRR@10: mean of 1 / rank of the first right chapter.

Each method covers for the other's blind spot. Keyword search gets every code-based question and
fewer than half of the paraphrases; semantic search is the reverse. Hybrid keeps the best of both.

### The "no answer" trade-off

| Similarity cut-off | Hit@1 | Hit@3 | Unanswerable: returned nothing |
|---|---|---|---|
| 0.50 | 85% | 97% | 0% |
| 0.55 | 85% | 97% | 17% |
| **0.58 (default)** | 85% | 97% | 17% |
| 0.60 | 76% | 88% | 33% |
| 0.62 | 74% | 79% | 50% |
| 0.65 | 59% | 68% | 83% |

The unanswerable questions were written to sound like the handbook, and their best matches
(0.52 to 0.65 cosine similarity) overlap with real paraphrased answers (0.58 to 0.68). No single
cut-off separates them, so the default favours answering real questions. Clearly off-topic
questions such as "chocolate cake recipe" or "who won the world cup" return nothing.

## What changed from the first version, and why

1. **Keyword search ORs the query words.** Postgres's web-search syntax ANDs every word, so a
   question had to contain only words found in one chunk. Keyword Hit@3 went from 18% to 74%.
2. **One confidence check for the whole query.** Dropping every candidate below the cut-off threw
   away good second and third results. Now the search answers if its best semantic match or a strong
   keyword match clears the bar, then shows the top results.
3. **Only strong keyword matches join the hybrid ranking.** Weak matches on everyday words
   ("allowed", "home") pushed the right semantic result down; hybrid Hit@1 rose from 68% to 85%.

## Tried and not adopted

- **Cross-encoder reranking** (`Xenova/ms-marco-MiniLM-L-6-v2` through fastembed) on the top 20
  hybrid candidates: the same Hit@1 (79%) for about 0.4 s more per query on a CPU, and its scores
  didn't separate unanswerable questions from paraphrased ones either.
- **bge's query instruction** ("Represent this sentence for searching relevant passages: "): hybrid
  Hit@3 fell from 97% to 94% at the best cut-off, and the scores shifted so that higher cut-offs
  dropped far more real answers.

## Caveats

- 40 questions is a small set, and the cut-offs above were chosen on the same questions, so expect
  somewhat lower numbers on new ones. A held-out set would be the next step.
- Results are per chapter, not per passage.
- The spaCy baseline is a reimplementation of the original prototype (one averaged word vector per
  document, 0.20 cut-off), run on the same corpus.
