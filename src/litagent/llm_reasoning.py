import re
from .grounding import ground_pmid_citations
from .providers import generate

def article_id(a):
    if a.pmid: return f'PMID:{a.pmid}'
    if a.pmcid: return a.pmcid
    if a.doi: return f'DOI:{a.doi}'
    if a.arxiv_id: return f'arXiv:{a.arxiv_id}'
    return f'{a.source}:{a.source_id}'

def _evidence_blocks(articles):
    return [
        f'[SOURCE {i}] ID={article_id(a)}\nTITLE={a.title}\nYEAR={a.year or "unknown"}\n'
        f'TYPE={"PREPRINT" if a.is_preprint else "SCHOLARLY"}\nACCESS={a.access_status}\n'
        f'ABSTRACT={a.abstract or "[not available]"}'
        for i, a in enumerate(articles, 1)
    ]

def articles_in_prompt(articles, max_chars=42000):
    """Articles whose identifier header survives prompt truncation (the model saw their ID)."""
    shown, offset = [], 0
    for a, block in zip(articles, _evidence_blocks(articles)):
        header_end = offset + block.index('\n')
        if header_end > max_chars:
            break
        shown.append(a)
        offset += len(block) + 2
    return shown

def pubmed_pmids_in_prompt(articles, max_chars=42000):
    """PMIDs the PubMed tool returned in this run and that were shown to the model."""
    return {a.pmid for a in articles_in_prompt(articles, max_chars) if a.pmid and 'pubmed' in a.source.lower()}

def build_prompt(question, articles, max_chars=42000):
    evidence=_evidence_blocks(articles)
    context='\n\n'.join(evidence)[:max_chars]
    system=('You are a scientific literature evidence synthesizer. Use ONLY the supplied evidence. '
            'Do not invent papers, identifiers, numerical results, or mechanisms. Every substantive scientific claim '
            'must cite one or more supplied source identifiers exactly as shown. Clearly distinguish preprint evidence. '
            'If the retrieved evidence does not answer the question, say INSUFFICIENT_EVIDENCE. End with a Limitations section.')
    return system, f'QUESTION:\n{question}\n\nRETRIEVED EVIDENCE:\n{context}'

def validate_citations(text, articles):
    allowed={article_id(a).rstrip('.,;)') for a in articles}; found=[]
    for pat in [r'PMID:\d+',r'PMC\d+',r'DOI:10\.\S+',r'arXiv:\d{4}\.\d+(?:v\d+)?']:
        found.extend(re.findall(pat,text))
    found=[x.rstrip('.,;)') for x in found]; invalid=[x for x in found if x not in allowed]
    valid=len(found)-len(invalid)
    return {'citation_count':len(found),'valid_citation_count':valid,'invalid_citations':invalid,
            'citation_identifier_validity':(valid/len(found) if found else None)}

def synthesize(question, articles, provider, model, temperature=0.1, max_chars=42000):
    system,prompt=build_prompt(question,articles,max_chars=max_chars)
    out=generate(provider,system,prompt,model,temperature)
    # Invented or unreturned PMIDs never pass through: their claims are removed (audit M6).
    grounding=ground_pmid_citations(out['text'],pubmed_pmids_in_prompt(articles,max_chars))
    out['text']=grounding.text
    out['pmid_grounding']=grounding.to_dict()
    out['citation_validation']=validate_citations(out['text'],articles)
    return out
