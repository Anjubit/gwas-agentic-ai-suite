from __future__ import annotations
from pathlib import Path
import json
from datetime import datetime
from jinja2 import Environment, FileSystemLoader, select_autoescape
from ..models import Article
from ..quality import evidence_label

def render_report(outdir: Path) -> Path:
    articles_path = outdir / "articles.json"
    if not articles_path.exists():
        raise FileNotFoundError(f"Missing {articles_path}")
    articles = [Article(**x) for x in json.loads(articles_path.read_text(encoding="utf-8"))]
    query = json.loads((outdir / "query.json").read_text(encoding="utf-8")) if (outdir/"query.json").exists() else {}
    manifest = json.loads((outdir / "manifest.json").read_text(encoding="utf-8")) if (outdir/"manifest.json").exists() else {}
    answer = json.loads((outdir / "answer.json").read_text(encoding="utf-8")) if (outdir/"answer.json").exists() else {}
    run_metrics = json.loads((outdir / "metrics.json").read_text(encoding="utf-8")) if (outdir/"metrics.json").exists() else {}

    template_dir = Path(__file__).resolve().parent.parent / "templates"
    env = Environment(loader=FileSystemLoader(template_dir), autoescape=select_autoescape(["html"]))
    template = env.get_template("report.html")
    scored = []
    for a in articles:
        label, score = evidence_label(a)
        scored.append({"article": a, "quality_label": label, "quality_score": score})
    scored.sort(key=lambda x: (x["article"].is_preprint, -x["quality_score"], -(x["article"].year or 0)))

    metrics = {
        "total": len(articles),
        "peer_reviewed": sum(1 for a in articles if not a.is_preprint),
        "preprints": sum(1 for a in articles if a.is_preprint),
        "fulltext_or_oa": sum(1 for a in articles if a.access_status in ("FULL_TEXT_OA", "OA_LINK_AVAILABLE", "PREPRINT_AVAILABLE")),
        "with_doi": sum(1 for a in articles if a.doi),
    }
    html = template.render(
        title="Literature Evidence Report",
        query=query,
        manifest=manifest,
        scored=scored,
        metrics=metrics,
        generated=datetime.now().isoformat(timespec="seconds"),
        answer=answer,
        run_metrics=run_metrics,
    )
    dest = outdir / "index.html"
    dest.write_text(html, encoding="utf-8")
    return dest
