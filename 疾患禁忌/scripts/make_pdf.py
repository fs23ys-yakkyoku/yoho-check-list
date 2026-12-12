"""output/ の印刷用HTMLを、A4横のPDFにする（スマホでGitHubから見る用）。

使い方（疾患禁忌/ フォルダで実行。先に build.py）:
  python3 scripts/make_pdf.py

Playwright（pip install playwright と playwright install chromium）が必要。
無いPCでは、各HTMLをブラウザで開き「印刷 → PDFに保存（A4・横・背景のグラフィックをオン）」でも同じものが作れる。
"""
import pathlib

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).resolve().parent.parent / "output"
FILES = ["監査台用", "投薬台用", "一覧_PDF用"]


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        for n in FILES:
            pg.goto((OUT / f"{n}.html").as_uri())
            name = "一覧" if n == "一覧_PDF用" else n
            pg.pdf(path=str(OUT / f"{name}.pdf"), format="A4", landscape=True, print_background=True)
            print(f"{name}.pdf")
        b.close()


if __name__ == "__main__":
    main()
