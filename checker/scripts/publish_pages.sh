#!/usr/bin/env bash
# checker/web/ のページを、公開用リポジトリ（fs23ys-yakkyoku/tokushu-checker、GitHub Pages）に写す。
# 写すのはページのファイルだけ（薬のデータは入れない。データは Firestore から読む）。
# 使い方：bash scripts/publish_pages.sh <公開用リポジトリのフォルダ>
set -euo pipefail
WEB="$(cd "$(dirname "$0")/../web" && pwd)"
DEST="${1:?公開用リポジトリのフォルダを指定してください}"
[ -d "$DEST/.git" ] || { echo "Git のフォルダではありません：$DEST"; exit 1; }
# 念のため：データや鍵らしいファイルが web/ に紛れていたら止める
if find "$WEB" -type f \( -name '*.json' -o -name '*.xlsx' -o -name '*.csv' -o -name '*.xml' \) | grep -q .; then
  echo "web/ にデータらしいファイルがあります。写すのをやめました。"; exit 1
fi
find "$DEST" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -R "$WEB"/. "$DEST"/
touch "$DEST/.nojekyll"
cat > "$DEST/README.md" <<'MD'
# 特殊条件チェッカー（公開ページ）

処方鑑査用のページです（GitHub Pages）。ここは、非公開リポジトリの `checker/web/` から写したものです。**ここを直接直さないでください。**
ページの中身は採用品と添付文書の情報だけで、患者情報は扱いません。データ本体はこのリポジトリには入っていません（Cloud Firestore から読み取りだけで読みます）。
MD
ls -A "$DEST"
