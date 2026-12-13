# 用法指定がある採用薬の早見表（初期鑑査用）

## 成果物（output/）
- `早見表.pdf` / `早見表.html` … A4横・印刷用の早見表（薬品名のあいうえお順）
- `判定結果_全件.xlsx` / `判定結果_全件.csv` … 内服797品目すべての判定（載せる／載せない、根拠の項目番号、添付文書ID・URL）
- `要確認リスト.csv` … 判定に迷った品目、参考結果と食い違った品目

## 作り方（再実行する場合）
```
python3 scripts/fetch_pmda.py --all   # PMDAから電子添文を取得（cache/ に保存、取得済みは再取得しない）
python3 scripts/screen.py             # 用法に関係する記載を拾い出す
python3 scripts/build.py              # work/decisions.tsv の判定から CSV/Excel/HTML を作成
node scripts/pdf.js                   # HTML → PDF
```
- 判定は `work/decisions.tsv`（添付文書IDごと）。キーワードに該当しなかった品目は自動で「載せない」。
- 対象：採用薬リストのYJコード5〜7桁目が001〜399（内服）の品目から漢方・生薬を除いたもの。

## 外用剤版（吸入薬を除く・剤形ごと）
- `output_gaiyo/外用_早見表.pdf` / `.html` … 剤形ごと（貼付剤／眼科用／塗布剤／点鼻・点耳／坐剤・腟剤・浣腸／口腔・咽頭用）に分けた早見表
- `output_gaiyo/外用_判定結果_全件.xlsx` / `.csv` … 外用226品目の判定（剤形・根拠・URL）
- `output_gaiyo/外用_要確認リスト.csv`
```
python3 scripts/gaiyo_fetch.py --all   # 外用剤（吸入薬を除く）の電子添文を取得
python3 scripts/gaiyo_dump.py 50       # 未判定の品目を判定用に表示
python3 scripts/gaiyo_build.py         # work_gaiyo/decisions.tsv から出力を作成
node scripts/gaiyo_pdf.js              # HTML → PDF
```
- 掲載基準：時間・間隔（就寝前、貼り替え間隔など）／部位（貼付部位、部位を変える）／量の上限（1日1回まで、枚数・g数）／使い方（振る、使用順、密封しない、遮光、入浴など）。回数だけの指定と、点眼剤共通・ステロイド外用剤の定型の注意だけの品目は載せない。
- 「標準用法（1回量・回数）」列（2026-12-13 追加）：掲載した全品目に、添付文書6項（用法及び用量）の1回量・回数を載せる。`scripts/gaiyo_std.py` が6項の文から抜き出し、効能・年齢で用法が分かれる品目などは6項の原文を読んで手で書いた（同ファイルの MANUAL）。添付文書にない内容は足さない。6項の原文は全件CSV/Excelの「標準用法（添付文書6項）」列にある。

## 添付文書XMLとの照らし合わせ
- XMLの置き場は `特殊条件/input/pmda_xml/`（リポジトリ全体で共通）。
- `python3 scripts/check_with_xml.py ../特殊条件/input/pmda_xml` で、抜き出した6・7・14項をXMLと照らし合わせる（結果は `work/XML照合結果.tsv`）。
- XMLが無い品目の一覧：`output/XMLが無い品目.csv`（メディナビ取り込み用：`output/XML取得用_*.csv`）。

## 画面版の公開（2026-12-13 ユーザー決定）
- 公開先：公開リポジトリ `fs23ys-yakkyoku/yoho-hayamihyo`（GitHub Pages、main・/(root)）→ https://fs23ys-yakkyoku.github.io/yoho-hayamihyo/
- 正本はこのフォルダの `output/早見表.html`。直したら、公開リポジトリの `index.html` にそのまま上書きコピーして push する（公開リポジトリを直接直さない）。
- 公開リポジトリには `index.html`・`README.md`・`.nojekyll` だけを置く。判定結果のExcel/CSV、採用薬リスト、添付文書XMLは置かない。
