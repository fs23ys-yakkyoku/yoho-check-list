"""upload.py の確認：形のおかしい Excel で止まること・販売中止を入れないこと（原本は書き換えず、コピーで試す）。
使い方：checker フォルダで  python3 tests/upload_check.py"""
import json, pathlib, shutil, subprocess, sys, tempfile
import openpyxl

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent.parent / "特殊条件" / "output" / "特殊条件の注意一覧.xlsx"
UP = HERE.parent / "scripts" / "upload.py"
tmp = pathlib.Path(tempfile.mkdtemp())
failed = 0

def variant(name, edit):
    p = tmp / f"{name}.xlsx"
    shutil.copy(SRC, p)
    wb = openpyxl.load_workbook(p); ws = wb["特殊条件の注意"]; edit(ws); wb.save(p)
    return p

def run(p, *extra):
    return subprocess.run([sys.executable, str(UP), "--xlsx", str(p), *extra], capture_output=True, text=True)

def check(name, ok, detail=""):
    global failed
    print(("OK   " if ok else "NG   ") + name + ("" if ok else "  → " + detail))
    failed += not ok

def head_idx(ws, name):
    return [c.value for c in ws[1]].index(name) + 1

# 列名を変えた
p = variant("rename", lambda ws: setattr(ws.cell(1, head_idx(ws, "条件")), "value", "条件（変更）"))
r = run(p, "--key", "/nonexistent.json")
check("列名を変えたExcelは止まる", r.returncode != 0 and "必須の列がありません" in r.stdout and "アップロードしていません" in r.stdout, r.stdout[-300:])

# 状態に4つ以外の値
p = variant("badstate", lambda ws: setattr(ws.cell(5, head_idx(ws, "状態")), "value", "採用"))
r = run(p, "--key", "/nonexistent.json")
check("状態に4つ以外の値があると止まる", r.returncode != 0 and "5行目：状態「採用」" in r.stdout, r.stdout[-300:])

# 状態が空
p = variant("emptystate", lambda ws: setattr(ws.cell(6, head_idx(ws, "状態")), "value", None))
r = run(p, "--key", "/nonexistent.json")
check("状態が空の行があると止まる", r.returncode != 0 and "6行目" in r.stdout, r.stdout[-300:])

# 販売中止・確認待ち・採用外を混ぜる
def mix(ws):
    c = head_idx(ws, "状態")
    ws.cell(2, c).value = "販売中止"; ws.cell(3, c).value = "販売中止"
    ws.cell(4, c).value = "確認待ち"; ws.cell(10, c).value = "採用外"
p = variant("mix", mix)
out = tmp / "rows.json"
r = run(p, "--export", str(out))
rows = json.loads(out.read_text(encoding="utf-8"))
check("状態ごとの行数と合計を表示する", "販売中止：    2 行" in r.stdout and "確認待ち：    1 行" in r.stdout and "採用外：    1 行" in r.stdout and "合計　： 1635 行" in r.stdout, r.stdout)
check("販売中止の行はアップロードするデータに入らない", len(rows) == 1633 and all(x["状態"] != "販売中止" for x in rows))
check("根拠XMLファイル名はアップロードするデータに入らない", ".xml" not in out.read_text(encoding="utf-8"))

# 採用品一覧：品名・処理状況・成分名だけを入れる（在庫数・薬価などは入れない）
pout = tmp / "products.json"
r = run(SRC, "--export-products", str(pout))
prods = json.loads(pout.read_text(encoding="utf-8"))
check("採用品一覧を書き出し、品目数を表示する", len(prods) > 1000 and f"採用品一覧：{len(prods)} 品目" in r.stdout, r.stdout[-300:])
check("採用品一覧は「品名・処理・成分名」だけ", all(set(p) == {"品名", "処理", "成分名"} for p in prods))
check("成分名は添付文書XMLから取る（例：ムコダイン → L-カルボシステイン）",
      any(p["品名"].startswith("ムコダイン") and "L-カルボシステイン" in p["成分名"] for p in prods))

# 採用品一覧の「特殊条件」に決まった値以外があると止まる（コピーした 特殊条件 フォルダで試す）
sp = tmp / "特殊条件"
(sp / "work" / "在庫").mkdir(parents=True)
src_csv = SRC.parent.parent / "work" / "在庫" / "最終掲載日.csv"
lines = src_csv.read_text(encoding="utf-8-sig").splitlines()
lines[1] = lines[1].rsplit(",", 1)[0] + ",よく分からない"
(sp / "work" / "在庫" / "最終掲載日.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
r = run(SRC, "--special", str(sp), "--key", "/nonexistent.json")
check("採用品一覧の処理状況が決まった値以外なら止まる", r.returncode != 0 and "決まった値" in r.stdout and "アップロードしていません" in r.stdout, r.stdout[-300:])

# 鍵ファイルがリポジトリの中なら止まる
fake = HERE.parent / "checker-key-test.json"
fake.write_text("{}")
try:
    r = run(SRC, "--key", str(fake))
    check("鍵ファイルがリポジトリの中なら止まる", r.returncode != 0 and "リポジトリの中" in (r.stdout + r.stderr), r.stdout[-200:] + r.stderr[-300:])
finally:
    fake.unlink()

shutil.rmtree(tmp)
print("\nすべて OK" if not failed else f"\n{failed} 件 NG")
sys.exit(1 if failed else 0)
