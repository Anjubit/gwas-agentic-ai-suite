# Set the GWAS_* environment variables for gwas-agentic-ai-suite.
#
# Usage (bash or zsh), from anywhere:
#     source setup_env.sh
#
# Tool locations are set relative to the repository root. Reference data, input data
# and site-specific values are read from a local env file: $GWAS_ENV_FILE if set,
# otherwise <repo root>/.env (copy .env.example to .env and fill it in). Values already
# exported in your shell take precedence over both.
#
# If GWAS_HARMONISATION_REFERENCE_ROOT is set, this script also writes the harmoniser's
# local reference bundle (harmoniser/reference_bundles/reference-bundle.anju.yaml,
# ignored by Git) from the committed template, because the harmoniser reads bundle paths
# literally and does not expand variables.

if [ -n "${BASH_SOURCE[0]:-}" ]; then
    _gwas_src="${BASH_SOURCE[0]}"
elif [ -n "${ZSH_VERSION:-}" ]; then
    eval '_gwas_src="${(%):-%x}"'
else
    _gwas_src="$0"
fi
GWAS_SUITE_ROOT="$(cd "$(dirname "$_gwas_src")" && pwd)"
export GWAS_SUITE_ROOT
unset _gwas_src

# 1. Local, user-filled values (never committed).
_gwas_env_file="${GWAS_ENV_FILE:-$GWAS_SUITE_ROOT/.env}"
if [ -f "$_gwas_env_file" ]; then
    while IFS= read -r _gwas_line || [ -n "$_gwas_line" ]; do
        case "$_gwas_line" in
            ''|'#'*) continue ;;
        esac
        _gwas_key="${_gwas_line%%=*}"
        _gwas_value="${_gwas_line#*=}"
        # Keep a value that is already exported in the shell.
        if [ -z "$(eval "printf '%s' \"\${$_gwas_key:-}\"")" ]; then
            export "$_gwas_key=$_gwas_value"
        fi
    done < "$_gwas_env_file"
else
    echo "setup_env.sh: no env file at $_gwas_env_file (copy .env.example to .env); reference variables are unset" >&2
fi
unset _gwas_env_file _gwas_line _gwas_key _gwas_value

# 2. Tool locations, relative to the repository root.
export GWAS_BUILD_AGENT_ROOT="${GWAS_BUILD_AGENT_ROOT:-$GWAS_SUITE_ROOT/build-resolver}"
export GWAS_BUILD_AGENT_EXECUTABLE="${GWAS_BUILD_AGENT_EXECUTABLE:-$GWAS_BUILD_AGENT_ROOT/.venv/bin/gwas-build-agent}"
export GWAS_HARMONISER_ROOT="${GWAS_HARMONISER_ROOT:-$GWAS_SUITE_ROOT/harmoniser}"
export GWAS_HARMONISER_PYTHON="${GWAS_HARMONISER_PYTHON:-$GWAS_HARMONISER_ROOT/.venv/bin/python}"
export GWAS_POSTGWAS_ROOT="${GWAS_POSTGWAS_ROOT:-$GWAS_SUITE_ROOT/postgwas}"
export GWAS_POSTGWAS_PYTHON="${GWAS_POSTGWAS_PYTHON:-$GWAS_POSTGWAS_ROOT/.venv/bin/python}"
export GWAS_LITERATURE_ROOT="${GWAS_LITERATURE_ROOT:-$GWAS_SUITE_ROOT/literature}"
export GWAS_LITERATURE_PYTHON="${GWAS_LITERATURE_PYTHON:-$GWAS_LITERATURE_ROOT/.venv/bin/python}"
export GWAS_AGENTIC_LITERATURE_ROOT="${GWAS_AGENTIC_LITERATURE_ROOT:-$GWAS_LITERATURE_ROOT}"
export GWAS_HUB_PYTHON="${GWAS_HUB_PYTHON:-$GWAS_SUITE_ROOT/hub/.venv/bin/python}"

# 3. Harmoniser reference bundle rendered from the committed template.
_gwas_template="$GWAS_HARMONISER_ROOT/reference_bundles/reference-bundle.anju.template.yaml"
_gwas_bundle="$GWAS_HARMONISER_ROOT/reference_bundles/reference-bundle.anju.yaml"
if [ -n "${GWAS_HARMONISATION_REFERENCE_ROOT:-}" ] && [ -f "$_gwas_template" ]; then
    _gwas_escaped=$(printf '%s' "$GWAS_HARMONISATION_REFERENCE_ROOT" | sed 's/[\\&|]/\\&/g')
    sed "s|\${GWAS_HARMONISATION_REFERENCE_ROOT}|$_gwas_escaped|g" "$_gwas_template" > "$_gwas_bundle.tmp"
    if [ -f "$_gwas_bundle" ] && cmp -s "$_gwas_bundle.tmp" "$_gwas_bundle"; then
        rm -f "$_gwas_bundle.tmp"
    else
        mv "$_gwas_bundle.tmp" "$_gwas_bundle"
    fi
    export GWAS_HARMONIZATION_REFERENCE_BUNDLE="${GWAS_HARMONIZATION_REFERENCE_BUNDLE:-$_gwas_bundle}"
    unset _gwas_escaped
else
    echo "setup_env.sh: GWAS_HARMONISATION_REFERENCE_ROOT is unset; harmoniser reference bundle not written" >&2
fi
unset _gwas_template _gwas_bundle

# 4. Report what is still missing (nothing is guessed).
for _gwas_var in GWAS_BUILD_REFERENCE_ROOT GWAS_HARMONISATION_REFERENCE_ROOT GWAS_POSTGWAS_REFERENCE_ROOT \
        GWAS_PLINK GWAS_BUILD_HOWARD_INPUT; do
    if [ -z "$(eval "printf '%s' \"\${$_gwas_var:-}\"")" ]; then
        echo "setup_env.sh: $_gwas_var is not set (see docs/GETTING_STARTED.md)" >&2
    fi
done
unset _gwas_var
