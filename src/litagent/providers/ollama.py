import time, requests

def generate(system, prompt, model, base_url='http://localhost:11434', temperature=0.1):
    t0=time.perf_counter()
    r=requests.post(base_url.rstrip('/')+'/api/chat', json={
        'model':model,
        'messages':[{'role':'system','content':system},{'role':'user','content':prompt}],
        'stream':False,
        'options':{'temperature':temperature},
    }, timeout=600)
    r.raise_for_status(); d=r.json(); latency=time.perf_counter()-t0
    ec=d.get('eval_count'); ed=d.get('eval_duration'); p=d.get('prompt_eval_count')
    return {
        'provider':'ollama','model':model,'text':d.get('message',{}).get('content',''),
        'latency_s':latency,'prompt_tokens':p,'completion_tokens':ec,
        'total_tokens':(p+ec if p is not None and ec is not None else None),
        'tokens_per_s':(ec/(ed/1e9) if ec and ed else None),
        'raw_metrics':{k:d.get(k) for k in ['load_duration','prompt_eval_duration','eval_duration','total_duration','done_reason'] if k in d}
    }
