# 特殊条件チェッカー（処方鑑査用Webページ）

決まりは `CLAUDE.md`（第11章に、ユーザーと確認して決めたことを追記）。使う人向けの手順は `手順書.md`。
公開ページ：https://fs23ys-yakkyoku.github.io/tokushu-checker/

## 中身
| ファイル | 役割 |
|---|---|
| `web/` | 公開するページ（GitHub Pages：公開用リポジトリ fs23ys-yakkyoku/tokushu-checker に `scripts/publish_pages.sh` で写す）（`index.html`・`app.js`・`search.js`・`style.css`・`config.js`） |
| `scripts/upload.py` | 原本 `../特殊条件/output/特殊条件の注意一覧.xlsx` → Firestore の丸ごと入れ替え |
| `firestore.rules` | 誰でも読める／書き込みはすべて拒否 |
| `firebase.json` | Firestore ルールの設定（`npx firebase-tools deploy --only firestore:rules`） |
| `tests/` | 動作確認（下記） |

## Firestore の中身
- コレクション `checker`
  - `meta`：`version`（版番号）・`chunks`（データ文書の数）・`rowCount`・`counts`（状態ごとの行数）・`updatedAt`（最後にアップロードした日時、日本時間）
  - `data_v{版}_{番号}`：`rows` に約400行ずつの JSON 文字列（1文書 450KB 以下）。今のデータで5文書。
- ページは開くたびに `meta` だけ読み、版が手元の保存データと同じなら読み直さない（1回の読み取りで済む）。
- `upload` は新しい版のデータを全部書いてから `meta` を切り替える。2つ前より古い版は消す（1つ前は、ちょうど読み込み中のPCのために次回まで残す）。
- ページに出さない「根拠XMLファイル」はアップロードしない（原本には残る）。販売中止の行も入れない。

## 相手薬の判定（1つ目の版）
「併用薬の減量」「併用で用法変更」「服用間隔」の行について、同じ入力の**ほかの語**で当たった薬の
成分名（末尾の「カリウム」「塩酸塩」「水和物」などを外した形も）と品名の本体（剤形・規格より前）が、
条件／要約／原文の中に文字として出てくれば強調する（3文字以上の名前だけ使う）。
文字の一致だけなので、「アスピリン以外の…」のような否定の文でも強調される。カードには、どの語・どの文字で当たったかを出す。

## 動作確認（開発用）
```
python3 scripts/upload.py --check                               # 原本の形の確認と行数
python3 tests/upload_check.py                                   # 形のおかしいExcelで止まるか・販売中止を外すか
python3 scripts/upload.py --export tests/.rows.json && node tests/page.test.js tests/.rows.json   # ページ（偽のFirestore）
npx firebase emulators:exec --only firestore --project demo-checker "node tests/rules.test.js"     # ルール（エミュレーター）
npx firebase emulators:exec --only firestore --project demo-checker "bash tests/e2e_emulator.sh"   # upload→ページの通し
node tests/rules_live_check.js                                  # 公開後：本番で書き込みが拒否されるか
```
（ページのテストには playwright、ルールのテストには firebase-tools・@firebase/rules-unit-testing・firebase が必要）
