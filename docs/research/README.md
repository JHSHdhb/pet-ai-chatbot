# Can a model use the veterinary facts it learns?

[Project overview](../../README.md) · [中文摘要](README.zh-CN.md) · 18 December 2026

**A model could recall two percentages separately and still struggle to say which was larger.** In our controlled experiment, both model families answered about half of the two-choice comparisons correctly. The wording of the question and who performed the comparison made a large difference.

These are offline research results. The chatbot continues to use its existing backend. The experiments do not establish clinical safety or measure the product's relevance and latency targets.

## How we tested learning

We selected 152 published prevalence estimates from 13 VetCompass papers. Each of 38 groups contained two conditions and two study populations. The more frequently recorded condition in one population was the less frequent one in the other. This let us ask whether a model used the population named in the question. Every comparison stayed within one study population.

For each of six random seeds, we split the 38 groups evenly between two copies of the same base model. Each copy trained on 76 numbers and served as the control for the other half. We repeated this allocation with one fixed question or four rotating versions, keeping the numbers, order and update count matched. Training supervised individual percentages only. We tested recall without showing candidate numbers.

## What changed with the wording?

After 16 exposures per fact, we asked for the exact percentage with the original wording and with one question form withheld from training. The control column shows how often the other copy recalled that same fact with the withheld wording.

| Model | Training wording | Original | Withheld | Withheld, control |
|---|---|---:|---:|---:|
| Qwen3 | Fixed | 59.21% | 4.39% | 0.44% |
| Qwen3 | Rotating | 22.70% | 12.50% | 1.64% |
| OLMo 2 | Fixed | 62.28% | 9.65% | 0.99% |
| OLMo 2 | Rotating | 26.75% | 13.49% | 0.55% |

We subtracted each control score before comparing the training methods. Rotating the wording improved recall on the withheld question by **6.91 percentage points for Qwen3** and **4.28 for OLMo 2**. The respective 95% intervals were +3.48 to +10.34 and +1.85 to +6.70 points. These paired intervals describe variation over six seeds on this set of papers.

The gain depended on the rewrite. On 15 small edits to the original question, the average control-adjusted effect was +5.39 points for Qwen3 and −5.29 for OLMo 2. On four additional phrasings, only 3.73% and 1.97% of trained facts, respectively, were recalled correctly **all four times** after rotating the training wording.

## What helped the models compare two values?

We tested both directions of the comparison and both answer orders. The table uses facts seen 16 times during fixed-wording training. The first three rows score the model's choice between A and B. In the last two rows, a program compares two numbers generated separately by the model. Invalid numbers and ties count as failures for the program.

| How the comparison was made | Qwen3 | OLMo 2 |
|---|---:|---:|
| Ask the model directly, without numbers | 50.99% | 50.16% |
| Give the model the published numbers | 83.33% | 50.00% |
| Give the model its own answers to the original questions | 80.54% | 49.78% |
| Program compares answers to the original questions | 93.64% | 70.18% |
| Program compares answers to the withheld questions | 43.86% | 41.67% |

We supplied the correct population, year and condition names in both prompts. A wrong number can still give the correct ordering. **The 93.64% result measures ordering under those conditions.** Open-ended questions require identifying the relevant study and deciding whether the estimates are comparable.

In a follow-up check, we selected pairs where both original prompts elicited the exact numbers. Qwen3 got all four direct comparisons right in **3 of 171** such observations. OLMo 2 did so in **0 of 163**. These counts include repeated pairs across seeds.

## What did more training data change?

- **Initial study.** After training on 1,810 abstracts and 158 [OpenVetQA](https://huggingface.co/datasets/Douxgen/OpenVetQA-sft-v1) questions, Qwen3 scored 3.06 percentage points above its base model on 30 Silver questions from 15 papers. The paper-level 95% bootstrap interval spanned −2.68 to +10.90 points.
- **Research articles.** The expanded English training set used 1,851 [open-access papers](https://pmc.ncbi.nlm.nih.gov/tools/cloud/) and 7,019 body passages. At equal token budgets, adding passages beat repeating abstracts for predicting body text in all 79 development papers. Repeated abstracts performed better on both abstract evaluation sets.
- **Question matching.** After stricter overlap filtering, we trained on 4,199 Korean [PetQA](https://huggingface.co/datasets/humane-lab/PetQA) pairs. Matching a reference answer to its original question among four choices reached 97.51%. Hiding questions during training still gave 96.03%. This task measures source matching and leaves the medical quality of the answer unverified.

## Scope and next test

The expanded study used [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) and [OLMo-2-0425-1B-Instruct](https://huggingface.co/allenai/OLMo-2-0425-1B-Instruct). Its 133 jobs included 93 full-parameter training runs, 6 base evaluations and 34 diagnostics, totaling 11.67 A100 GPU-hours. Reloading the 50 models in the comparison experiment reproduced all 15,200 original choices.

The studies may share clinics or animals. Only 12 of the 152 estimates came from cats. We reused development data for follow-up analyses and kept the expanded study's formal test sets out of model evaluation. Independent veterinary review is pending. This summary shares aggregate findings only.

The next test will start from a natural question with no preselected study. We will score source selection, recovery of both values, correct ordering and the decision to decline a comparison when evidence is missing or incompatible.
