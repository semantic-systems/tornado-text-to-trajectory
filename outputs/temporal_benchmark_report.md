# Temporal tagging benchmark: regex, HeidelTime, LLM (stage 47)

Silver validation slice (stage 45): 166 of 231 articles have a publication date and take part (113 tornado-level, 53 episode-level). Truth: the local start dates of the target's tornadoes; δ is the distance from the closest named day to that interval. LLM: `Qwen/Qwen3-14B`, temperature 0; 6 failed calls for LLM (Qwen3-14B), 9 failed calls for LLM (Qwen3-14B, calendar), 0 failed calls for LLM (Qwen3-14B, thinking) (failed calls count as no dates). *calendar* lists the week up to the publication date with weekdays, says to anchor on the publication date, and asks for each distinct expression once (`temporal.LLM_PROMPT_CAL`); *thinking* is the plain prompt with Qwen3's reasoning on.

## headline + lead

| system | any day | δ = 0 | δ ≤ 1 | δ ≤ 7 | wrong only | days per article | day precision |
|---|---:|---:|---:|---:|---:|---:|---:|
| regex (linker now) | 66% | 39% | 43% | 56% | 23% | 0.9 | 50% |
| regex, fixed | 69% | 46% | 53% | 61% | 16% | 1.0 | 66% |
| HeidelTime + TreeTagger | 68% | 45% | 51% | 59% | 17% | 0.9 | 63% |
| HeidelTime, no POS | 66% | 43% | 49% | 57% | 17% | 0.9 | 63% |
| LLM (Qwen3-14B) | 77% | 49% | 57% | 65% | 19% | 1.1 | 61% |
| LLM (Qwen3-14B, calendar) | 72% | 49% | 57% | 63% | 15% | 1.1 | 58% |
| LLM (Qwen3-14B, thinking) | 68% | 48% | 56% | 63% | 12% | 0.9 | 72% |

## whole text

| system | any day | δ = 0 | δ ≤ 1 | δ ≤ 7 | wrong only | days per article | day precision |
|---|---:|---:|---:|---:|---:|---:|---:|
| regex (linker now) | 89% | 62% | 69% | 80% | 20% | 2.4 | 41% |
| regex, fixed | 92% | 71% | 78% | 82% | 14% | 2.4 | 51% |
| HeidelTime + TreeTagger | 94% | 72% | 81% | 84% | 13% | 2.8 | 48% |
| HeidelTime, no POS | 92% | 70% | 77% | 81% | 14% | 2.6 | 48% |
| LLM (Qwen3-14B) | 92% | 74% | 80% | 82% | 12% | 3.0 | 44% |
| LLM (Qwen3-14B, calendar) | 89% | 72% | 78% | 82% | 10% | 3.0 | 45% |
| LLM (Qwen3-14B, thinking) | 93% | 77% | 83% | 86% | 10% | 2.5 | 56% |

## δ = 0 by publication lag (whole text)

| system | 0–1 d (n=54) | 2–7 d (n=69) | 8–30 d (n=5) | 31–365 d (n=18) | > 1 y (n=20) |
|---|---:|---:|---:|---:|---:|
| regex (linker now) | 48% | 80% | 80% | 56% | 40% |
| regex, fixed | 74% | 81% | 80% | 56% | 40% |
| HeidelTime + TreeTagger | 74% | 81% | 80% | 61% | 45% |
| HeidelTime, no POS | 72% | 81% | 80% | 50% | 40% |
| LLM (Qwen3-14B) | 87% | 70% | 100% | 78% | 45% |
| LLM (Qwen3-14B, calendar) | 83% | 72% | 80% | 72% | 40% |
| LLM (Qwen3-14B, thinking) | 89% | 74% | 80% | 72% | 55% |

## Paired comparison (whole text, δ = 0)

- regex (linker now) vs regex, fixed: δ = 0 only for regex (linker now) in 0 articles, only for regex, fixed in 15 (exact McNemar p = 0.00).
- HeidelTime + TreeTagger vs regex, fixed: δ = 0 only for HeidelTime + TreeTagger in 6 articles, only for regex, fixed in 4 (exact McNemar p = 0.75).
- HeidelTime, no POS vs regex, fixed: δ = 0 only for HeidelTime, no POS in 2 articles, only for regex, fixed in 4 (exact McNemar p = 0.69).
- LLM (Qwen3-14B) vs regex, fixed: δ = 0 only for LLM (Qwen3-14B) in 18 articles, only for regex, fixed in 13 (exact McNemar p = 0.47).
- LLM (Qwen3-14B, calendar) vs regex, fixed: δ = 0 only for LLM (Qwen3-14B, calendar) in 15 articles, only for regex, fixed in 13 (exact McNemar p = 0.85).
- LLM (Qwen3-14B, thinking) vs regex, fixed: δ = 0 only for LLM (Qwen3-14B, thinking) in 14 articles, only for regex, fixed in 5 (exact McNemar p = 0.06).
- LLM (Qwen3-14B) vs HeidelTime + TreeTagger: δ = 0 only for LLM (Qwen3-14B) in 15 articles, only for HeidelTime + TreeTagger in 12 (exact McNemar p = 0.70).
- LLM (Qwen3-14B, calendar) vs HeidelTime + TreeTagger: δ = 0 only for LLM (Qwen3-14B, calendar) in 13 articles, only for HeidelTime + TreeTagger in 13 (exact McNemar p = 1.00).
- LLM (Qwen3-14B, thinking) vs HeidelTime + TreeTagger: δ = 0 only for LLM (Qwen3-14B, thinking) in 12 articles, only for HeidelTime + TreeTagger in 5 (exact McNemar p = 0.14).
