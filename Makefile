.PHONY: test doctor

test:
	python -m pytest -q

doctor:
	gwas-build-agent doctor
