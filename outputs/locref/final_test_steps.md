# What each step adds — test parts

Every row has everything above it; strict F1 (GANDR: the share of annotated descriptions found exactly). The first row is the LLM without the few-shot examples and without any clean-up; the last is the frozen pipeline. Difference: to the row above, averaged over the models, with its 99 % interval (paired bootstrap over articles) and p, Holm-corrected over the rows of the same dataset. A secondary analysis (decision 35).

## lgl (588 articles, 5088 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 77.5 | 79.2 | 71.8 | 59.0 | 71.9 | – | – |
| + three examples | 80.6 | 79.0 | 76.1 | 61.5 | 74.3 | +2.4 [+1.7, +3.2] | 0.0012 |
| + names trimmed | 81.8 | 79.7 | 76.8 | 62.3 | 75.1 | +0.8 [+0.5, +1.1] | 0.0012 |
| + no organisations | 82.2 | 81.6 | 79.8 | 64.1 | 76.9 | +1.8 [+1.5, +2.1] | 0.0012 |
| + repeated names | 82.2 | 81.8 | 81.9 | 71.2 | 79.3 | +2.4 [+1.7, +3.1] | 0.0012 |
| + NER members | 81.4 | 81.2 | 81.4 | 73.7 | 79.4 | +0.2 [-0.4, +0.8] | 0.5517 |
| + adjudicator | 82.0 | 82.2 | 81.8 | 75.2 | 80.3 | +0.8 [+0.6, +1.1] | 0.0012 |

## geovirus (229 articles, 2170 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 90.5 | 88.9 | 88.7 | 75.2 | 85.8 | – | – |
| + three examples | 92.4 | 89.1 | 90.1 | 81.6 | 88.3 | +2.5 [+1.3, +4.0] | 0.0012 |
| + names trimmed | 93.6 | 90.8 | 91.0 | 81.8 | 89.3 | +1.0 [+0.5, +1.5] | 0.0012 |
| + no organisations | 93.6 | 90.9 | 92.3 | 82.5 | 89.8 | +0.6 [+0.3, +0.9] | 0.0012 |
| + repeated names | 93.2 | 90.7 | 92.1 | 87.0 | 90.8 | +0.9 [+0.1, +1.5] | 0.0080 |
| + NER members | 92.5 | 90.1 | 91.8 | 88.8 | 90.8 | +0.1 [-0.8, +0.8] | 0.8247 |
| + adjudicator | 92.6 | 90.4 | 92.1 | 89.4 | 91.1 | +0.3 [+0.1, +0.6] | 0.0012 |

## trnews (118 articles, 1317 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 86.5 | 85.8 | 81.0 | 66.4 | 79.9 | – | – |
| + three examples | 88.6 | 86.4 | 84.0 | 67.6 | 81.6 | +1.7 [+0.1, +3.4] | 0.0104 |
| + names trimmed | 90.4 | 87.5 | 85.2 | 69.2 | 83.1 | +1.5 [+0.7, +2.4] | 0.0012 |
| + no organisations | 90.5 | 89.7 | 87.2 | 71.2 | 84.6 | +1.5 [+0.9, +2.3] | 0.0012 |
| + repeated names | 90.9 | 90.2 | 89.5 | 79.1 | 87.4 | +2.8 [+1.6, +4.1] | 0.0012 |
| + NER members | 90.5 | 89.8 | 89.5 | 83.2 | 88.2 | +0.8 [-0.2, +2.0] | 0.0338 |
| + adjudicator | 91.0 | 90.4 | 90.1 | 84.8 | 89.1 | +0.8 [+0.4, +1.4] | 0.0012 |

## geowebnews (40 articles, 485 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 86.5 | 85.2 | 81.3 | 66.4 | 79.9 | – | – |
| + three examples | 87.5 | 88.6 | 83.7 | 67.3 | 81.8 | +1.9 [-0.7, +4.6] | 0.1232 |
| + names trimmed | 89.8 | 88.8 | 84.1 | 67.5 | 82.6 | +0.8 [+0.2, +1.6] | 0.0012 |
| + no organisations | 90.3 | 90.4 | 85.6 | 69.7 | 84.0 | +1.4 [-0.1, +3.1] | 0.0438 |
| + repeated names | 90.5 | 90.8 | 88.1 | 76.8 | 86.5 | +2.5 [+0.3, +4.5] | 0.0184 |
| + NER members | 90.5 | 90.8 | 88.5 | 79.5 | 87.3 | +0.8 [-1.6, +3.0] | 0.3438 |
| + adjudicator | 90.9 | 91.7 | 88.7 | 82.6 | 88.5 | +1.2 [+0.4, +2.0] | 0.0012 |

## humset467 (467 articles, 7745 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 50.3 | 46.4 | 51.2 | 43.7 | 47.9 | – | – |
| + three examples | 50.4 | 47.2 | 49.5 | 44.2 | 47.8 | -0.1 [-0.6, +0.5] | 0.7003 |
| + names trimmed | 50.5 | 47.2 | 49.5 | 44.2 | 47.8 | +0.0 [-0.0, +0.1] | 0.2948 |
| + no organisations | 50.5 | 47.2 | 49.4 | 44.2 | 47.8 | -0.0 [-0.0, -0.0] | 0.0012 |
| + repeated names | 50.6 | 47.4 | 50.1 | 49.7 | 49.4 | +1.6 [+1.3, +1.9] | 0.0012 |
| + NER members | 49.9 | 47.4 | 49.2 | 49.2 | 48.9 | -0.5 [-0.9, -0.2] | 0.0012 |
| + adjudicator | 49.9 | 47.4 | 49.1 | 49.5 | 49.0 | +0.1 [-0.0, +0.2] | 0.0444 |

## harvey2017 (200 articles, 350 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 81.9 | 80.1 | 80.1 | 65.4 | 76.9 | – | – |
| + three examples | 84.6 | 81.5 | 83.7 | 67.5 | 79.3 | +2.5 [+0.4, +4.6] | 0.0110 |
| + names trimmed | 84.9 | 81.5 | 84.0 | 67.5 | 79.5 | +0.1 [+0.0, +0.6] | 1.0000 |
| + no organisations | 84.9 | 82.6 | 84.8 | 67.9 | 80.0 | +0.6 [+0.2, +1.0] | 0.0012 |
| + repeated names | 84.9 | 82.5 | 84.9 | 67.6 | 80.0 | -0.1 [-0.2, +0.1] | 1.0000 |
| + NER members | 84.0 | 82.0 | 84.0 | 68.0 | 79.5 | -0.5 [-2.6, +1.3] | 1.0000 |
| + adjudicator | 83.9 | 82.6 | 83.6 | 68.6 | 79.7 | +0.2 [-0.6, +0.9] | 1.0000 |

## fgloctweet (1868 articles, 1175 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 79.2 | 76.4 | 77.1 | 69.7 | 75.6 | – | – |
| + three examples | 81.3 | 77.4 | 80.8 | 68.4 | 77.0 | +1.4 [-0.0, +2.8] | 0.0342 |
| + names trimmed | 81.3 | 77.4 | 80.8 | 68.4 | 77.0 | +0.0 [+0.0, +0.0] | 1.0000 |
| + no organisations | 81.2 | 78.2 | 81.4 | 68.9 | 77.4 | +0.5 [+0.1, +0.8] | 0.0032 |
| + repeated names | 81.3 | 78.2 | 81.5 | 70.1 | 77.7 | +0.3 [+0.1, +0.5] | 0.0020 |
| + NER members | 83.1 | 80.6 | 82.3 | 74.2 | 80.0 | +2.3 [+1.1, +3.6] | 0.0012 |
| + adjudicator | 83.6 | 81.1 | 82.2 | 74.4 | 80.3 | +0.3 [-0.0, +0.6] | 0.0342 |

## gandr (400 articles, 398 gold spans)

| step | gemma-4-31b | qwen3.8-27b | gemma-4-26b-a4b | gemma-4-e4b | mean | difference [99 %] | p (Holm) |
|---|---|---|---|---|---|---|---|
| LLM alone, without examples | 97.7 | 91.0 | 96.2 | 59.8 | 86.2 | – | – |
| + three examples | 98.5 | 93.0 | 96.2 | 65.3 | 88.3 | +2.1 [+0.3, +3.9] | 0.0252 |
| + names trimmed | 98.5 | 93.0 | 96.2 | 65.3 | 88.3 | +0.0 [+0.0, +0.0] | 1.0000 |
| + no organisations | 98.5 | 93.0 | 96.2 | 65.3 | 88.3 | +0.0 [+0.0, +0.0] | 1.0000 |
| + repeated names | 98.5 | 93.0 | 96.2 | 65.3 | 88.3 | +0.0 [+0.0, +0.0] | 1.0000 |
| + NER members | 98.5 | 93.0 | 96.2 | 65.3 | 88.3 | +0.0 [+0.0, +0.0] | 1.0000 |
| + adjudicator | 98.5 | 93.0 | 96.2 | 65.3 | 88.3 | +0.0 [+0.0, +0.0] | 1.0000 |

