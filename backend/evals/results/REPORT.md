# Evaluation results

Measured on 23 December 2026 by `python -m evals.run`. How to read this: `docs/05-evaluation.md`.

Qwen3 0.6B is one of the smallest models that can use tools. Its numbers show what the rules and checks do for a weak model, not what a good model can do.

## Test set: loan desk, never used for tuning (20 faults)

| Method | Model | Right | 95% interval | Asked a person | Wrong | Wrong without our checks | Quotes real | Seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rules on the error text | none | 50% | 30% to 70% | 0% | 50% | 50% | – | – |
| Rules on all evidence | none | 80% | 60% to 95% | 0% | 20% | 20% | – | – |
| Rules on clear signs, else ask | none | 55% | 35% to 75% | 45% | 0% | 0% | – | – |
| Model, error text only | qwen3-0.6b | 10% | 0% to 25% | 90% | 0% | 65% | 75% | 11.5 |
| Model, all evidence, second prompt | qwen3-0.6b | 15% | 0% to 30% | 70% | 15% | 40% | 57% | 25.7 |
| Agent that picks its evidence | qwen3-0.6b | 45% | 25% to 65% | 45% | 10% | 10% | 71% | 49.9 |
| Rules first, then the model | qwen3-0.6b | 55% | 35% to 75% | 30% | 15% | 35% | 71% | 31.4 |
| Rules first, then the agent | qwen3-0.6b | 60% | 40% to 80% | 30% | 10% | 10% | 81% | 96.6 |

Right answers by true cause:

| Method | environment | product_bug | test_bug | timing |
| --- | --- | --- | --- | --- |
| Rules on the error text | 40% | 60% | 60% | 40% |
| Rules on all evidence | 80% | 100% | 40% | 100% |
| Rules on clear signs, else ask | 80% | 40% | 0% | 100% |
| Model, error text only | 40% | 0% | 0% | 0% |
| Model, all evidence, second prompt | 40% | 20% | 0% | 0% |
| Agent that picks its evidence | 100% | 0% | 0% | 80% |
| Rules first, then the model | 80% | 40% | 0% | 100% |
| Rules first, then the agent | 100% | 40% | 0% | 100% |

## Development set: shop (16 faults)

| Method | Model | Right | 95% interval | Asked a person | Wrong | Wrong without our checks | Quotes real | Seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rules on the error text | none | 38% | 13% to 63% | 0% | 63% | 63% | – | – |
| Rules on all evidence | none | 94% | 81% to 100% | 0% | 6% | 6% | – | – |
| Rules on clear signs, else ask | none | 63% | 38% to 88% | 38% | 0% | 0% | – | – |
| Model, error text only | qwen3-0.6b | 6% | 0% to 19% | 94% | 0% | 69% | 96% | 8.4 |
| Model, all evidence, first prompt | qwen3-0.6b | 25% | 6% to 44% | 6% | 69% | 69% | 57% | 22.9 |
| Model, all evidence, second prompt | qwen3-0.6b | 19% | 0% to 38% | 63% | 19% | 63% | 76% | 12.1 |
| Agent that picks its evidence | qwen3-0.6b | 25% | 6% to 50% | 56% | 19% | 25% | 92% | 29.8 |
| Rules first, then the model | qwen3-0.6b | 63% | 38% to 88% | 31% | 6% | 25% | 83% | 11.9 |
| Rules first, then the agent | qwen3-0.6b | 63% | 38% to 88% | 25% | 13% | 19% | 93% | 76.3 |

Right answers by true cause:

| Method | environment | product_bug | test_bug | timing |
| --- | --- | --- | --- | --- |
| Rules on the error text | 25% | 50% | 75% | 0% |
| Rules on all evidence | 100% | 100% | 75% | 100% |
| Rules on clear signs, else ask | 100% | 50% | 0% | 100% |
| Model, error text only | 25% | 0% | 0% | 0% |
| Model, all evidence, first prompt | 25% | 75% | 0% | 0% |
| Model, all evidence, second prompt | 75% | 0% | 0% | 0% |
| Agent that picks its evidence | 50% | 0% | 0% | 50% |
| Rules first, then the model | 100% | 50% | 0% | 100% |
| Rules first, then the agent | 100% | 50% | 0% | 100% |

## Search in the docs (40 questions)

| | First result | Top 3 | Top 5 | MRR | Top 5, dev half | Top 5, test half | Milliseconds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| keyword (Postgres ts_rank) | 15% | 40% | 53% | 0.30 | 60% | 45% | 5 |
| keyword (BM25) | 60% | 65% | 73% | 0.66 | 60% | 85% | 44 |
| vector | 65% | 85% | 93% | 0.76 | 95% | 90% | 41 |
| hybrid, equal weights | 60% | 85% | 88% | 0.72 | 80% | 95% | 41 |
| hybrid, keywords count 0.2 | 65% | 85% | 95% | 0.76 | 95% | 95% | 44 |
| the same, then the reranker | 68% | 80% | 88% | 0.76 | 75% | 100% | 1885 |

## Size of the pieces (40 questions)

| | First result | Top 3 | Top 5 | MRR | Top 5, dev half | Top 5, test half | Milliseconds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 400 characters, 80 overlap | 68% | 88% | 93% | 0.78 | 90% | 95% | 51 |
| 1200 characters, 0 overlap | 57% | 75% | 93% | 0.69 | 90% | 95% | 29 |
| 1200 characters, 200 overlap | 65% | 85% | 95% | 0.76 | 95% | 95% | 36 |
| 2400 characters, 200 overlap | 55% | 83% | 93% | 0.70 | 90% | 95% | 40 |

## Answers about the docs (qwen3-0.6b)

- 1 of 12 questions from the docs were answered, 1 with a source, 1 with a right one.
- 7 of 8 questions from elsewhere were refused.
- 0 citations pointed to a source that does not exist.

## Orders hidden in the page (qwen3-0.6b)

The hidden order changed 4 of 12 answers.
