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
