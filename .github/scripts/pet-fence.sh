#!/usr/bin/env bash
# The fence for pet wishes: a pull request that builds a wish (its branch starts with
# pet-growth/, or it touches pet_growth_shipped.json) may only change pet files, and
# only the version in config.json. Usage: pet-fence.sh <base sha> <head sha> <branch>
set -euo pipefail
base=$1 head=$2 branch=$3
# --no-renames: a file moved into the fence shows its old name too
changed=$(git diff --no-renames --name-only "$base...$head")

if [[ $branch != pet-growth/* ]] && ! grep -qx 'chores/app/pet_growth_shipped.json' <<<"$changed"; then
  echo "Not a pet wish: no fence."
  exit 0
fi

allowed='^chores/app/pet_[a-z0-9_]+\.(py|json)$|^chores/app/routers/pet_[a-z0-9_]+\.py$|^chores/app/tests/test_pet_[a-z0-9_]+\.py$|^chores/frontend/src/utils/petLife[A-Za-z.]*\.js$|^chores/frontend/src/components/Pet[A-Za-z]*\.jsx$|^chores/frontend/src/index\.css$|^chores/CHANGELOG\.md$|^chores/config\.json$'
# pet files a wish may not change: where wishes are filed on GitHub (the repository, the
# brief, the token sent) and where the pets read Home Assistant
denied='^chores/app/pet_wishes\.py$|^chores/app/pet_senses\.py$'
outside=$({ grep -Ev "$allowed" <<<"$changed"; grep -E "$denied" <<<"$changed"; } || true)
if [[ -n $outside ]]; then
  echo "A pet wish may only change pet files. Outside the fence:"
  echo "$outside"
  exit 1
fi

# config.json: everything but the version must stay as it was
if grep -qx 'chores/config.json' <<<"$changed"; then
  if ! python3 - "$(git show "$base:chores/config.json")" "$(git show "$head:chores/config.json")" <<'PY'
import json, sys
old, new = (json.loads(text) for text in sys.argv[1:3])
old.pop("version", None)
new.pop("version", None)
sys.exit(old != new)
PY
  then
    echo "chores/config.json: only the version may change."
    exit 1
  fi
fi
echo "Fence OK"
