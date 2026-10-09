from .ollama import generate as ollama_generate
from .cloud import groq, openrouter, mistral, gemini

def generate(provider, system, prompt, model, temperature=0.1):
    provider=provider.lower()
    if provider=='ollama': return ollama_generate(system,prompt,model,temperature=temperature)
    if provider=='groq': return groq(system,prompt,model,temperature)
    if provider=='openrouter': return openrouter(system,prompt,model,temperature)
    if provider=='mistral': return mistral(system,prompt,model,temperature)
    if provider=='gemini': return gemini(system,prompt,model,temperature)
    raise ValueError(f'Unknown provider: {provider}')
