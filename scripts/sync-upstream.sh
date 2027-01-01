#!/usr/bin/env bash
# Merge a new release of the original integration (wlcrs/huawei_solar) into
# Huawei Solar Plus. Usage:  scripts/sync-upstream.sh 2.4.0
#
# Git follows the rename custom_components/huawei_solar -> huawei_solar_plus,
# so most upstream changes apply by themselves. After the merge:
#   1. resolve conflicts (keep our additions, marked "Huawei Solar Plus")
#   2. check the leftover references printed below
#   3. uv run pytest --snapshot-update && uv run pytest && uv run ruff check .
#   4. bump "version" in manifest.json, update CHANGELOG.md, tag, release
set -euo pipefail
tag="${1:?give the upstream tag, e.g. 2.4.0}"
git remote get-url upstream >/dev/null 2>&1 ||
  git remote add upstream https://github.com/wlcrs/huawei_solar.git
git fetch upstream --tags --force
git -c merge.renameLimit=20000 -c diff.renames=true \
  merge --no-ff --no-commit "refs/tags/${tag}" || true
echo
echo "Check the merge (git status). Leftover references to the old package:"
grep -rn "custom_components\.huawei_solar\b\|custom_components/huawei_solar\b" \
  --include='*.py' --include='*.toml' . | grep -v huawei_solar_plus | grep -v '^./.venv' || true
