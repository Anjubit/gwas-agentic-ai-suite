# GitHub Guide

## Before the first commit

Make sure large GWAS data and reference databases are outside the repository. `.gitignore` excludes common local data/results paths and SQLite references.

```bash
cd gwas-build-agent
git init
git status
git add .
git commit -m "Initial release: GWAS Build Agent v1.0.0"
```

## Create a remote repository

Create an empty GitHub repository named `gwas-build-agent`, then:

```bash
git branch -M main
git remote add origin git@github.com:YOUR_USERNAME/gwas-build-agent.git
git push -u origin main
```

If you use HTTPS instead of SSH, use the HTTPS remote shown by GitHub.

## Recommended repository settings

- enable branch protection for `main`;
- require the test workflow to pass before merge;
- use issues for bugs/feature requests;
- create releases using semantic version tags such as `v1.0.0`;
- do not upload licensed/restricted GWAS datasets or large reference resources.

## Release checklist

1. `python -m pytest -q`
2. run at least one real GRCh37 and one real GRCh38 validation
3. update `CHANGELOG.md`
4. bump version in `pyproject.toml` and `__init__.py`
5. commit
6. tag: `git tag v1.0.0`
7. push tag: `git push origin v1.0.0`
