# Model strategy

Use Ollama/local models as the **primary thesis condition**: reproducible, offline-capable, no per-token API bill, privacy by default, and directly measurable local compute requirements.

Recommended local set: **Llama 3.2 3B, Qwen3 4B, Gemma 3 4B**. Add a small Phi-family model only if the exact Ollama tag is available on your machine.

Cloud models are reasonable as **external reference points** when the input is public literature/public GWAS summary information and institutional policy permits cloud use.

Recommended cloud set: **Gemini Flash-Lite free-tier model** and **Groq-hosted GPT-OSS 20B on the free plan while available**. A fixed free OpenRouter model can be added. `openrouter/free` is useful for exploration but not ideal for the final thesis because its underlying model may change between requests.

Record exact provider, model ID, date, plan, rate limits, temperature and prompt for every experiment.
