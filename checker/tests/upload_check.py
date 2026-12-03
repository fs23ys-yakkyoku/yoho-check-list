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
