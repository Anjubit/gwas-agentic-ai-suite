import os, time, requests

def _openai_compat(name, base, env_key, system, prompt, model, temperature=0.1, extra=None):
    key=os.getenv(env_key)
    if not key: raise RuntimeError(f'Missing {env_key}')
    h={'Authorization':f'Bearer {key}','Content-Type':'application/json'}
    if extra: h.update(extra)
    t0=time.perf_counter()
    r=requests.post(base.rstrip('/')+'/chat/completions',headers=h,json={
        'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}],
        'temperature':temperature},timeout=600)
    r.raise_for_status(); d=r.json(); latency=time.perf_counter()-t0; u=d.get('usage') or {}
    p=u.get('prompt_tokens'); c=u.get('completion_tokens')
    return {'provider':name,'model':model,'text':d['choices'][0]['message']['content'],'latency_s':latency,
            'prompt_tokens':p,'completion_tokens':c,'total_tokens':u.get('total_tokens'),
            'tokens_per_s':(c/latency if c else None),'raw_metrics':{'id':d.get('id')}}

def groq(system,prompt,model,temperature=0.1):
    return _openai_compat('groq','https://api.groq.com/openai/v1','GROQ_API_KEY',system,prompt,model,temperature)

def openrouter(system,prompt,model,temperature=0.1):
    return _openai_compat('openrouter','https://openrouter.ai/api/v1','OPENROUTER_API_KEY',system,prompt,model,temperature,
                          {'HTTP-Referer':'https://localhost','X-Title':'Literature Evidence Agent'})

def mistral(system,prompt,model,temperature=0.1):
    return _openai_compat('mistral','https://api.mistral.ai/v1','MISTRAL_API_KEY',system,prompt,model,temperature)

def gemini(system,prompt,model,temperature=0.1):
    key=os.getenv('GEMINI_API_KEY')
    if not key: raise RuntimeError('Missing GEMINI_API_KEY')
    t0=time.perf_counter()
    r=requests.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',params={'key':key},json={
        'system_instruction':{'parts':[{'text':system}]},
        'contents':[{'role':'user','parts':[{'text':prompt}]}],
        'generationConfig':{'temperature':temperature}},timeout=600)
    r.raise_for_status(); d=r.json(); latency=time.perf_counter()-t0
    text=''.join(p.get('text','') for p in d['candidates'][0]['content']['parts']); u=d.get('usageMetadata',{})
    p=u.get('promptTokenCount'); c=u.get('candidatesTokenCount')
    return {'provider':'gemini','model':model,'text':text,'latency_s':latency,'prompt_tokens':p,'completion_tokens':c,
            'total_tokens':u.get('totalTokenCount'),'tokens_per_s':(c/latency if c else None),'raw_metrics':u}
