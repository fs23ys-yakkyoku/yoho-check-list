# 特殊条件チェッカー（処方鑑査用Webページ）

決まりは `CLAUDE.md`（第11章・第12章に、ユーザーと確認して決めたことを追記。画面は第12章）。使う人向けの手順は `手順書.md`。
公開ページ：https://fs23ys-yakkyoku.github.io/tokushu-checker/

## 中身
| ファイル | 役割 |
|---|---|
| `web/` | 公開するページ（GitHub Pages：公開用リポジトリ fs23ys-yakkyoku/tokushu-checker に `scripts/publish_pages.sh` で写す）（`index.html`・`app.js`・`search.js`・`style.css`・`config.js`） |
| `scripts/upload.py` | 原本 `../特殊条件/output/特殊条件の注意一覧.xlsx` と採用品一覧 → Firestore の丸ごと入れ替え |
| `scripts/products.py` | 採用品一覧：`../特殊条件/work/在庫/最終掲載日.csv`（品名・処理状況）＋添付文書XMLの成分名 |
| `firestore.rules` | 誰でも読める／書き込みはすべて拒否 |
| `firebase.json` | Firestore ルールの設定（`npx firebase-tools deploy --only firestore:rules`） |
| `tests/` | 動作確認（下記） |

## Firestore の中身
- コレクション `checker`
  - `meta`：`version`（版番号）・`chunks`（データ文書の数）・`rowCount`・`counts`（状態ごとの行数）・`updatedAt`（最後にアップロードした日時、日本時間）
  - `data_v{版}_{番号}`：`rows` に約400行ずつの JSON 文字列（1文書 450KB 以下）。今のデータで5文書。
  - `products_v{版}_{番号}`：`products` に採用品一覧の JSON 文字列（`品名`・`処理`・`成分名` だけ。今のデータで1文書、約150KB）。`meta` の `productChunks`・`productCount` で数を示す
- ページは開くたびに `meta` だけ読み、版が手元の保存データと同じなら読み直さない（1回の読み取りで済む）。
- `meta` に `productChunks` がない古いデータでもページは動く（一致しない語は「この表に一致なし（…の可能性）」と出す）。
- `upload` は新しい版のデータを全部書いてから `meta` を切り替える。2つ前より古い版は消す（1つ前は、ちょうど読み込み中のPCのために次回まで残す）。
- ページに出さない「根拠XMLファイル」はアップロードしない（原本には残る）。販売中止の行も入れない。

## 一致しない語の見分け（CLAUDE.md 第12章 #5）
注意の表に当たらない語は、採用品一覧で見分ける：照合済み（既存・該当なし・追加済み）の採用品 →「特殊条件なし」、
下書き待ちの採用品 →「採用品だが未確認」、採用品にない →「採用品に該当なし」。
表の品名と採用品一覧の品名は、会社名の「」・（医療用）・先頭の〔〕を外して突き合わせる。

## 相手薬の判定（CLAUDE.md 第12章 #8）
「併用薬の減量」「併用で用法変更」「服用間隔」の行について、同じ入力の**ほかの語**で当たった薬の
成分名（末尾の「カリウム」「塩酸塩」「水和物」などを外した形も）と品名の本体（剤形・規格より前）が、
**条件／要約**の中に文字として出てくれば強調する（3文字以上の名前だけ使う。原文は使わない）。
- その行の薬自身の成分名は数えない（例：タケルダの要約の「アスピリン」）。
- 直後が「以外」の名前は数えない（例：「アスピリン以外の血小板凝集抑制薬」）。
- 相手側の名前には、表に当たった行のほか、採用品一覧の品名・成分名も使う（表に注意のない薬も相手になれる）。
- 文字の一致だけなので、「クマリン系」のような分類名では当たらない。赤の欄にその旨を出す。どの語・どの文字で当たったかも行に出す。

## 動作確認（開発用）
```
python3 scripts/upload.py --check                               # 原本の形の確認と行数
python3 tests/upload_check.py                                   # 形のおかしいExcelで止まるか・販売中止を外すか・採用品一覧
python3 scripts/upload.py --export tests/.rows.json --export-products tests/.products.json
node tests/page.test.js tests/.rows.json tests/.products.json   # ページ（偽のFirestore、Surface の大きさ。SHOT=フォルダ で画面を保存）
npx firebase emulators:exec --only firestore --project demo-checker "node tests/rules.test.js"     # ルール（エミュレーター）
npx firebase emulators:exec --only firestore --project demo-checker "bash tests/e2e_emulator.sh"   # upload→ページの通し
node tests/rules_live_check.js                                  # 公開後：本番で書き込みが拒否されるか
```
（ページのテストには playwright、ルールのテストには firebase-tools・@firebase/rules-unit-testing・firebase が必要）
