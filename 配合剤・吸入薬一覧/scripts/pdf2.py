import sys
from playwright.sync_api import sync_playwright
import pypdfium2 as pdfium
maxp=int(sys.argv[3])
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto('file://'+sys.argv[1])
    n=lambda s: len(pdfium.PdfDocument(pg.pdf(prefer_css_page_size=True, print_background=True, scale=s)))
    lo,hi=0.5,1.0
    if n(1.0)<=maxp: lo=1.0
    else:
        for _ in range(8):
            m=(lo+hi)/2
            lo,hi=(m,hi) if n(m)<=maxp else (lo,m)
    s=lo if lo==1.0 else lo-0.005
    pg.pdf(path=sys.argv[2], prefer_css_page_size=True, print_background=True, scale=s); print('scale',round(s,3))
    b.close()
