# Pet Triage Chatbot

A veterinary triage prototype for cats and dogs, combining FAISS dense vector
retrieval (RAG), LLM inference, and an asynchronous FastAPI/SSE backend.
The pipeline prioritizes recognized emergency signs and returns structured
guidance with traceable sources.

Evaluation targets are a 27% improvement in triage relevance and a 30% reduction
in end-to-end latency, pending measurement against matched baselines.

Planned work includes curating veterinary clinical cases and fine-tuning a
4B-parameter open-weights LLM with LoRA/SFT. This direction focuses on guidance
for multi-symptom descriptions and high-recall emergency-room (ER) escalation,
with local inference independent of external LLM APIs.
