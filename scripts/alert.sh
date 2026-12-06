#!/usr/bin/env bash
# Hata → "sistem-uyarisi" etiketli Issue aç/yorum ekle (GitHub sahibe e-posta atar). Başarı → açık uyarıyı kapat.
set -uo pipefail
STATE="$1"; WF="$2"; URL="$3"
gh label create sistem-uyarisi --color B60205 --description "Pipeline hatası" 2>/dev/null || true
OPEN=$(gh issue list --label sistem-uyarisi --state open --json number --jq '.[0].number' 2>/dev/null)
if [ "$STATE" = "failure" ]; then
  BODY="**$WF** başarısız: $URL

Son run_log satırı:
\`\`\`
$(tail -c 1500 reports/run_log.jsonl 2>/dev/null | tail -1)
\`\`\`"
  if [ -n "$OPEN" ]; then gh issue comment "$OPEN" --body "$BODY"
  else gh issue create --title "Sistem uyarısı: $WF başarısız" --label sistem-uyarisi --body "$BODY"; fi
elif [ -n "$OPEN" ]; then
  gh issue close "$OPEN" --comment "$WF yeniden başarılı çalıştı: $URL"
fi
