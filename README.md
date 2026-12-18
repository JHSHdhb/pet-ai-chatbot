# Pet Triage Chatbot

A veterinary triage prototype for cats and dogs, combining FAISS dense vector
retrieval (RAG), LLM inference, and an asynchronous FastAPI/SSE backend.
The pipeline prioritizes recognized emergency signs and returns structured
guidance with traceable sources.

Evaluation targets are a 27% improvement in triage relevance and a 30% reduction
in end-to-end latency, pending measurement against matched baselines.

## Veterinary knowledge experiments

Can a model use a published statistic when the question changes? We tested
full-parameter training on Qwen3 and OLMo 2. Both recalled more statistics
with familiar wording, yet direct comparisons of two trained values stayed
close to chance. The research models remain offline. Clinical triage performance
has not been established.

[Research summary](docs/research/README.md) · [中文研究摘要](docs/research/README.zh-CN.md)
