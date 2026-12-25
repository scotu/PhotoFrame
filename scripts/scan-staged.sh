#!/bin/sh
set -eu
if [ "${SKIP_GITLEAKS:-}" = 1 ]; then
    echo 'Skipping staged secret scan (SKIP_GITLEAKS=1)' >&2
    exit 0
fi
if ! command -v gitleaks >/dev/null; then
    echo 'Missing gitleaks. Run brew install gitleaks or use SKIP_GITLEAKS=1 for a deliberate one-off.' >&2
    exit 1
fi
exec gitleaks git --pre-commit --staged --redact
