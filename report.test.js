import test from "node:test";
import assert from "node:assert/strict";
import { readFile, stat } from "node:fs/promises";

const root = new URL("./data/", import.meta.url);

test("阅读报告数据：时间范围、总量与封面覆盖保持一致", async () => {
  const report = JSON.parse(await readFile(new URL("report.json", root), "utf8"));
  const regular = report.totals.reduce((sum, row) => sum + row.regular, 0);
  const books = new Set(report.books.map((book) => book.bib));

  assert.equal(report.meta.months, 32);
  assert.equal(report.meta.partialMonth, "2026-08");
  assert.equal(report.monthly.length, 32);
  assert.equal(regular, 52_051_630);
  assert.equal(report.quality.availableCovers, 1_440);
  assert.equal(report.books.length, 1_440);
  assert.equal(books.size, 1_440);
  assert.equal(report.atlas.columns * report.atlas.rows >= report.books.length, true);
});

test("阅读报告资源：封面图集已生成且不是空文件", async () => {
  const atlas = await stat(new URL("cover-atlas.webp", root));
  assert.equal(atlas.isFile(), true);
  assert.equal(atlas.size > 100_000, true);
});

test("阅读宇宙数据：馆藏样本与图集映射完整", async () => {
  const catalog = JSON.parse(await readFile(new URL("collection-sample/catalog.json", root), "utf8"));
  const atlas = await stat(new URL("collection-sample/atlas.png", root));
  assert.equal(catalog.items.length, 10_500);
  assert.equal(Object.keys(catalog.icon_mapping).length, 10_500);
  assert.deepEqual(catalog.facets.theme.sort(), ["工业技术", "文学", "文教体育", "历史地理", "哲学宗教", "经济", "艺术"].sort());
  assert.equal(atlas.size > 10_000_000, true);
});

test("下载资源：20页阅读报告 PDF 已生成", async () => {
  const pdf = await stat(new URL("../downloads/shanghai-reading-report-2025.pdf", root));
  assert.equal(pdf.isFile(), true);
  assert.equal(pdf.size > 1_000_000, true);
});

test("1000条样本实验室：聚合守恒且不泄露行级身份字段", async () => {
  const raw = await readFile(new URL("reader-sample.json", root), "utf8");
  const sample = JSON.parse(raw);
  const actionTotal = sample.actions.reduce((sum, row) => sum + row.events, 0);
  const monthTotal = sample.timeline.months.reduce((sum, row) => sum + row.loan + row.renewal + row.return, 0);
  const ageReaders = sample.age.bands.reduce((sum, row) => sum + row.activeReaders, 0);

  assert.equal(sample.meta.sampleEvents, 1_000);
  assert.equal(actionTotal, 1_000);
  assert.equal(monthTotal, 1_000);
  assert.equal(sample.summary.regularLoans, 359);
  assert.equal(ageReaders, 144);
  assert.equal(sample.ageCategory.cells.every((cell) => Number.isInteger(cell.readerLevel) && !Object.hasOwn(cell, "activeReaders")), true);
  for (const forbidden of ["hor_borrower#", "ibarcode", '"birth"', "action_location", "bookname"]) {
    assert.equal(raw.includes(forbidden), false, `public aggregate contains forbidden field ${forbidden}`);
  }
});

test("阅读宇宙巡航：六种布局与潮汐反馈均已接入", async () => {
  const explorer = await readFile(new URL("../explorer.js", root), "utf8");
  const page = await readFile(new URL("../index.html", root), "utf8");

  assert.match(explorer, /CRUISE_LAYOUTS\s*=\s*\["galaxy", "category", "time", "color", "tile", "glyph"\]/);
  assert.match(explorer, /cruiseLayoutIndex\s*=\s*\(cruiseLayoutIndex \+ 1\) % CRUISE_LAYOUTS\.length/);
  assert.match(explorer, /_tideScale/);
  assert.match(explorer, /updateCruiseHud/);
  assert.match(page, /id="universeCruiseHud"/);
  assert.match(page, /id="universeCruise"[^>]+aria-pressed="false"/);
});
