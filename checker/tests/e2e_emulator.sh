#!/usr/bin/env bash
# 通しの確認：本物の upload.py で Firestore エミュレーターに2回入れ、本物のページで読む。
# 使い方（checker フォルダで、firebase-tools・firebase-admin・playwright が入った環境）：
#   npx firebase emulators:exec --only firestore --project demo-checker "bash tests/e2e_emulator.sh"
set -euo pipefail
cd "$(dirname "$0")/.."
export CHECKER_EMULATOR_PROJECT=demo-checker
TMP=$(mktemp -d)
cp ../特殊条件/output/特殊条件の注意一覧.xlsx "$TMP/v1.xlsx"

echo "--- 1回目の upload ---"
python3 scripts/upload.py --xlsx "$TMP/v1.xlsx"

# 2回目：1行直して、販売中止を2行・確認待ちを1行にする（原本は書き換えず、コピーで試す）
python3 - "$TMP/v1.xlsx" "$TMP/v2.xlsx" <<'PY'
import sys, openpyxl
wb = openpyxl.load_workbook(sys.argv[1]); ws = wb["特殊条件の注意"]
h = [c.value for c in ws[1]]
ws.cell(2, h.index("注意の要約") + 1).value = "【E2Eテスト】直した内容"
ws.cell(3, h.index("状態") + 1).value = "販売中止"
ws.cell(4, h.index("状態") + 1).value = "販売中止"
ws.cell(5, h.index("状態") + 1).value = "確認待ち"
wb.save(sys.argv[2])
PY
echo "--- 2回目の upload ---"
python3 scripts/upload.py --xlsx "$TMP/v2.xlsx"
echo "--- 3回目の upload（同じ内容） ---"
python3 scripts/upload.py --xlsx "$TMP/v2.xlsx"

echo "--- エミュレーターの中身を確かめ、ページで読む ---"
node tests/e2e_page.js "$FIRESTORE_EMULATOR_HOST"
rm -rf "$TMP"
