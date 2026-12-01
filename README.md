# 用法指定がある採用薬の早見表（初期鑑査用）

> 配合剤一覧・吸入薬の用法早見表は [配合剤・吸入薬一覧/](配合剤・吸入薬一覧/) にあります。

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
