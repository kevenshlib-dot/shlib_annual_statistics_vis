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
