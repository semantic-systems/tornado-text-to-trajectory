# Final test: run time and tokens

Descriptive, after the test (decision 39). Read from the stored runs under `final_test/`; written 2026-12-22 12:44 UTC.
Hardware: vLLM on 2 NVIDIA L40S (BF16), 16 requests at a time; wall clock on a shared server.

## LLM steps, all eight test parts

| run | million words | extraction h | adjudication h | s per 1,000 words | GPU hours | extraction input tokens per 1,000 words | extraction output tokens per 1,000 words | adjudication input tokens per 1,000 words | adjudication output tokens per 1,000 words | extraction answers | adjudication answers |
|---|---|---|---|---|---|---|---|---|---|---|---|

## Seconds per 1,000 words by dataset (extraction and adjudication)

| run | lgl | geovirus | trnews | geowebnews | humset467 | harvey2017 | fgloctweet | gandr |
|---|---|---|---|---|---|---|---|---|

## NER members (once per dataset, shared by all pipelines)

| member | device | million words | hours | s per 1,000 words |
|---|---|---|---|---|

Missing: gemma-4-31b: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; gemma-4-31b, no examples: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; qwen3.8-27b: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; qwen3.8-27b, no examples: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; gemma-4-26b-a4b: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; gemma-4-26b-a4b, no examples: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; gemma-4-e4b: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr; gemma-4-e4b, no examples: no manifest for lgl, geovirus, trnews, geowebnews, humset467, harvey2017, fgloctweet, gandr
