from __future__ import annotations
from pathlib import Path
from datetime import datetime
import csv, json, typer
from .runner import execute_search, execute_ask
from .report.render import render_report

app=typer.Typer(no_args_is_help=True, help='Provenance-aware literature evidence agent with Ollama-first reasoning.')

def _out(out):
    return out or (Path('outputs')/datetime.now().strftime('%Y%m%d-%H%M%S'))

@app.command()
def search(query:str, out:Path=typer.Option(None,'--out'), max_results:int=typer.Option(10,'--max-results'), include_arxiv:str=typer.Option('auto','--include-arxiv')):
    out=_out(out); run=execute_search(query,out,max_results,include_arxiv); report=render_report(out)
    typer.echo(f'Articles: {len(run.articles)}'); typer.echo(f'Report: {report}')

@app.command()
def ask(query:str, provider:str=typer.Option('ollama','--provider'), model:str=typer.Option('qwen3:4b','--model'), out:Path=typer.Option(None,'--out'), max_results:int=typer.Option(10,'--max-results'), include_arxiv:str=typer.Option('auto','--include-arxiv'), temperature:float=typer.Option(0.1,'--temperature')):
    out=_out(out); run,answer,metrics=execute_ask(query,out,provider,model,max_results,include_arxiv,temperature); report=render_report(out)
    typer.echo(f'Articles: {len(run.articles)}'); typer.echo(f'Model: {provider}/{model}'); typer.echo(f'LLM latency: {metrics["llm_latency_s"]:.2f}s'); typer.echo(f'Report: {report}')

@app.command()
def benchmark(benchmark_file:Path, provider:str=typer.Option('ollama','--provider'), models:str=typer.Option('llama3.2:3b,qwen3:4b,gemma3:4b','--models'), out:Path=typer.Option(Path('benchmark-output'),'--out'), max_results:int=typer.Option(8,'--max-results')):
    out.mkdir(parents=True,exist_ok=True); qs=[json.loads(x) for x in benchmark_file.read_text(encoding='utf-8').splitlines() if x.strip()]; rows=[]
    for model in [x.strip() for x in models.split(',') if x.strip()]:
        for i,q in enumerate(qs,1):
            d=out/(provider+'__'+model.replace(':','_').replace('/','_'))/f'q{i:03d}'
            try:
                _,ans,m=execute_ask(q['question'],d,provider,model,max_results,q.get('include_arxiv','auto'))
                rows.append({'question_id':q.get('id',i),'provider':provider,'model':model,'end_to_end_latency_s':m['end_to_end_latency_s'],'llm_latency_s':m['llm_latency_s'],'tokens_per_s':m.get('tokens_per_s'),'prompt_tokens':m.get('prompt_tokens'),'completion_tokens':m.get('completion_tokens'),'citation_identifier_validity':m.get('citation_validation',{}).get('citation_identifier_validity'),'invalid_citations':len(m.get('citation_validation',{}).get('invalid_citations',[])),'pmids_cited':(m.get('pmid_grounding') or {}).get('cited'),'pmids_verified':(m.get('pmid_grounding') or {}).get('verified'),'pmids_blocked':(m.get('pmid_grounding') or {}).get('blocked'),'abstained':'INSUFFICIENT_EVIDENCE' in ans.get('text',''),'error':''})
            except Exception as e:
                rows.append({'question_id':q.get('id',i),'provider':provider,'model':model,'error':f'{type(e).__name__}: {e}'})
    cols=sorted({k for r in rows for k in r}); csv_path=out/'benchmark_results.csv'
    with csv_path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(rows)
    (out/'benchmark_results.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    typer.echo(f'Benchmark: {csv_path}')

@app.command()
def report(out:Path=typer.Argument(...,exists=True,file_okay=False)):
    typer.echo(f'Report: {render_report(out)}')

if __name__=='__main__': app()
