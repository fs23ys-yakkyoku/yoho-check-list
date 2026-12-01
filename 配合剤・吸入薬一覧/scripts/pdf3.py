import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto('file://'+sys.argv[1])
    pg.pdf(path=sys.argv[2], prefer_css_page_size=True, print_background=True, scale=float(sys.argv[3])); b.close()
