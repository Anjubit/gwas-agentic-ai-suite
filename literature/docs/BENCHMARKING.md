# Thesis benchmarking

Use the same questions, retrieved evidence, prompt and temperature when comparing LLM reasoning.

Scientific metrics: Precision@K, Recall@K, nDCG@K, answer accuracy, claim faithfulness, citation precision, citation recall, hallucinated-citation rate, abstention accuracy.

Efficiency metrics: end-to-end latency, LLM latency, prompt/completion tokens, tokens/s, local RAM/model size, Ollama load/eval duration, cloud cost/question, rate-limit/API failures.

Recommended design: 30–50 curated GWAS literature questions + a general scientific literature QA benchmark such as LitQA2 if its usage conditions fit your study. Compare local Llama 3.2 3B vs Qwen3 4B vs Gemma 3 4B, then add Gemini Flash-Lite and Groq GPT-OSS 20B as cloud reference conditions.
