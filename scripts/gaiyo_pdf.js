// 早見表.html → 早見表.pdf（A4横）。はみ出しているセルも報告する。
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const out = path.resolve(__dirname, '..', 'output_gaiyo');
  const b = await chromium.launch();
  const pg = await b.newPage();
  await pg.goto('file://' + path.join(out, '外用_早見表.html'));
  await pg.emulateMedia({ media: 'print' });
  await pg.setViewportSize({ width: 1047, height: 740 }); // A4横の印刷幅相当
  await pg.waitForTimeout(300);
  const over = await pg.evaluate(() => [...document.querySelectorAll('td')]
    .filter(td => td.scrollWidth > td.clientWidth + 1)
    .map(td => td.parentElement.cells[0].textContent + ' | ' + td.className + ' | ' + td.textContent));
  const tight = await pg.evaluate(() => [...document.querySelectorAll('td')].filter(td => td.style.letterSpacing).map(td => td.className + ' ' + td.style.letterSpacing + ' ' + td.textContent));
  tight.forEach(t => console.log('字間調整:', t));
  over.forEach(o => console.log('はみ出し:', o));
  await pg.pdf({ path: path.join(out, '外用_早見表.pdf'), format: 'A4', landscape: true, printBackground: true,
    displayHeaderFooter: true, headerTemplate: '<span></span>',
    footerTemplate: '<div style="font-size:8pt;width:100%;text-align:center;font-family:IPAGothic"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
    margin: { top: '9mm', bottom: '11mm', left: '9mm', right: '9mm' } });
  await b.close();
  console.log('PDF出力完了');
})();
