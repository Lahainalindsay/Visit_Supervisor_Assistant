#!/usr/bin/env bash
# shellcheck disable=SC2034

# Usage:
#   source scripts/export_env.sh [path/to/.env]
# The script exports all variables defined in the specified .env file (default: project ./.env).

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "This script must be sourced so the variables stay in your shell:"
    echo "  source scripts/export_env.sh [path/to/.env]"
    exit 1
fi

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-${PROJECT_ROOT}/.env}"

if [[ ! -f "${ENV_FILE}" ]]; then
    echo "Env file not found: ${ENV_FILE}" >&2
    return 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

echo "Loaded environment variables from ${ENV_FILE}"
