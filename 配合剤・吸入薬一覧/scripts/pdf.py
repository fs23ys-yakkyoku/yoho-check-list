import sys, io
from playwright.sync_api import sync_playwright
import pypdfium2 as pdfium
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page()
    pg.goto('file://'+sys.argv[1])
    lo, hi = 0.5, 1.0
    def pages(s):
        return len(pdfium.PdfDocument(pg.pdf(prefer_css_page_size=True, print_background=True, scale=s)))
    if pages(1.0) == 1: lo = 1.0
    else:
        for _ in range(8):
            m=(lo+hi)/2
            if pages(m)==1: lo=m
            else: hi=m
    s=lo-0.005 if lo<1 else 1.0
    print('scale',round(s,3))
    pg.pdf(path=sys.argv[2], prefer_css_page_size=True, print_background=True, scale=s)
    b.close()
