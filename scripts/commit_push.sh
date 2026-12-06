#!/usr/bin/env bash
# Workflow sonunda: Repo A (bu repo) ve Repo B (site/) değişikliklerini commit'leyip gönderir.
set -euo pipefail
MSG="${1:-otomatik güncelleme}"
git config --global user.name "at-analiz-bot"
git config --global user.email "actions@users.noreply.github.com"
push_repo () {
  local dir="$1"; shift
  ( cd "$dir"
    git add -A "$@"
    if git diff --cached --quiet; then echo "$dir: değişiklik yok"; return 0; fi
    git commit -q -m "$MSG"
    for i in 1 2 3; do
      if git push -q; then return 0; fi
      git pull -q --rebase && continue
    done
    echo "$dir: push başarısız" >&2; return 1 )
}
push_repo . data models reports
if [ -d site/.git ]; then push_repo site .; fi
