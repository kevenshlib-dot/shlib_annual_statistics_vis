#!/usr/bin/env python3
"""Build the compact web dataset and cover atlas for the 2025 reading report.

Usage:
  python tools/reading-report/build.py \
    --source "/path/to/上图图书借阅统计+封面图" \
    --output prototype/reading-report-2025/data
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw


REG = "借阅次数(常规借书)"
INC = "借阅次数(含续借)"
TOP_REG = "借阅总数(常规借书)"
TOP_INC = "借阅总数(含续借)"


def clean(value):
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return None if math.isnan(float(value)) else round(float(value), 6)
    if pd.isna(value):
        return None
    return value


def records(frame: pd.DataFrame) -> list[dict]:
    return clean(frame.to_dict("records"))


def normalize_bib(series: pd.Series) -> pd.Series:
    return series.astype(str).str.replace(r"\.0$", "", regex=True)


def series_name(title: str) -> str:
    rules = [
        (r"寻宝记", "寻宝记"),
        (r"如果历史是一群喵", "如果历史是一群喵"),
        (r"米小圈", "米小圈"),
        (r"三体", "三体宇宙"),
        (r"哈利[·・ ]?波特", "哈利·波特"),
        (r"屁屁侦探", "屁屁侦探"),
        (r"猫武士", "猫武士"),
        (r"平凡的世界", "平凡的世界"),
        (r"皮皮鲁", "皮皮鲁"),
    ]
    for pattern, label in rules:
        if re.search(pattern, str(title), re.I):
            return label
    return "其他单书"


def build_atlas(image_dir: Path, bibs: list[str], output: Path) -> dict[str, dict]:
    cols = 40 if len(bibs) > 500 else 12
    cell_w, cell_h = 96, 132
    rows = math.ceil(len(bibs) / cols)
    atlas = Image.new("RGB", (cols * cell_w, rows * cell_h), "#09141e")
    draw = ImageDraw.Draw(atlas)
    mapping: dict[str, dict] = {}

    for idx, bib in enumerate(bibs):
        x, y = (idx % cols) * cell_w, (idx // cols) * cell_h
        path = image_dir / f"{bib}.jpg"
        try:
            cover = Image.open(path).convert("RGB")
            cover.thumbnail((cell_w - 8, cell_h - 8), Image.Resampling.LANCZOS)
            px = x + (cell_w - cover.width) // 2
            py = y + (cell_h - cover.height) // 2
            atlas.paste(cover, (px, py))
        except Exception:
            draw.rounded_rectangle((x + 5, y + 5, x + cell_w - 5, y + cell_h - 5), 8, fill="#17344a")
            draw.text((x + 12, y + 54), "NO COVER", fill="#73dce8")
        mapping[bib] = {
            "slot": idx,
            "col": idx % cols,
            "row": idx // cols,
            "x": x,
            "y": y,
        }

    output.mkdir(parents=True, exist_ok=True)
    atlas.save(output / "cover-atlas.webp", "WEBP", quality=86, method=6)
    return {"columns": cols, "rows": rows, "cellWidth": cell_w, "cellHeight": cell_h, "items": mapping}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    source = args.source.resolve()
    output = args.output.resolve()
    workbook = next(source.glob("*.xlsx"))
    image_dir = source / "images"

    monthly_cls = pd.read_excel(workbook, sheet_name="表1-每月分类(明细)")
    monthly_top = pd.read_excel(workbook, sheet_name="表2-每月Top300(仅图书)")
    yearly_cls = pd.read_excel(workbook, sheet_name="表3-每年分类(明细)")
    yearly_top = pd.read_excel(workbook, sheet_name="表4-每年Top300(仅图书)")
    monthly_top["bib_code"] = normalize_bib(monthly_top["bib_code"])
    yearly_top["bib_code"] = normalize_bib(yearly_top["bib_code"])

    monthly = monthly_cls.groupby("年月", as_index=False).agg(
        regular=(REG, "sum"), inclusive=(INC, "sum")
    )
    monthly["renewals"] = monthly["inclusive"] - monthly["regular"]
    monthly["renewal_rate"] = monthly["inclusive"] / monthly["regular"] - 1

    totals = monthly_cls.assign(year=monthly_cls["年月"].str[:4].astype(int)).groupby("year", as_index=False).agg(
        regular=(REG, "sum"), inclusive=(INC, "sum")
    )
    totals["renewals"] = totals["inclusive"] - totals["regular"]
    totals["renewal_rate"] = totals["inclusive"] / totals["regular"] - 1

    valid = yearly_cls[yearly_cls["一级大类"].notna()].copy()
    categories = valid.groupby(["年份", "一级大类", "一级大类名称"], as_index=False).agg(
        regular=(REG, "sum"), inclusive=(INC, "sum")
    )
    wide = categories.pivot(index=["一级大类", "一级大类名称"], columns="年份", values="regular").fillna(0).reset_index()
    for year in (2024, 2025, 2026):
        if year not in wide:
            wide[year] = 0
    wide["growth"] = np.where(wide[2024] > 0, wide[2025] / wide[2024] - 1, np.nan)
    wide["share"] = wide[2025] / wide[2025].sum()
    renewal_2025 = categories[categories["年份"] == 2025].set_index("一级大类")
    wide["renewal_rate"] = [
        renewal_2025.loc[c, "inclusive"] / renewal_2025.loc[c, "regular"] - 1 if c in renewal_2025.index else np.nan
        for c in wide["一级大类"]
    ]
    intensity = monthly_cls[monthly_cls["一级大类"].notna()].groupby("一级大类", as_index=False).agg(
        regular=(REG, "sum"), active_bib_months=("涉及品种数(bib_code)", "sum")
    )
    intensity["intensity"] = intensity["regular"] / intensity["active_bib_months"]
    wide = wide.merge(intensity[["一级大类", "intensity"]], on="一级大类", how="left")
    wide = wide.sort_values(2025, ascending=False)

    top_codes = wide.head(10)["一级大类"].tolist()
    heat = monthly_cls[monthly_cls["一级大类"].isin(top_codes)].groupby(["年月", "一级大类"], as_index=False)[REG].sum()
    heat = heat.pivot(index="一级大类", columns="年月", values=REG).fillna(0).reindex(top_codes)

    l3 = valid.pivot_table(index=["中图3级类号", "一级大类名称", "该类代表书(窗口内借阅最多)"], columns="年份", values=REG, aggfunc="sum", fill_value=0).reset_index()
    for year in (2024, 2025):
        if year not in l3:
            l3[year] = 0
    l3["growth"] = np.where(l3[2024] > 0, l3[2025] / l3[2024] - 1, np.nan)
    l3_sig = l3[(l3[2024] >= 50000) & (l3[2025] >= 50000)].copy()

    y2025 = yearly_top[yearly_top["年份"] == 2025].sort_values("名次").copy()
    y2024 = yearly_top[yearly_top["年份"] == 2024].sort_values("名次").copy()
    rank_pair = y2024[["bib_code", "书名", "名次", TOP_REG]].rename(columns={"名次": "rank_2024", TOP_REG: "loans_2024"}).merge(
        y2025[["bib_code", "书名", "名次", TOP_REG]].rename(columns={"名次": "rank_2025", TOP_REG: "loans_2025"}),
        on=["bib_code", "书名"], how="inner"
    )
    rank_pair["rank_change"] = rank_pair["rank_2024"] - rank_pair["rank_2025"]
    rank_pair["loan_growth"] = rank_pair["loans_2025"] / rank_pair["loans_2024"] - 1

    persistent = monthly_top.groupby(["bib_code", "书名"], as_index=False).agg(
        months=("年月", "nunique"), total=(TOP_REG, "sum"), best_rank=("名次", "min")
    ).sort_values(["months", "total"], ascending=[False, False])
    flow_bibs = persistent.head(16)["bib_code"].tolist()
    flows = monthly_top[(monthly_top["bib_code"].isin(flow_bibs)) & (monthly_top["年月"].str.startswith("2025"))][
        ["年月", "bib_code", "书名", "名次", TOP_REG]
    ].sort_values(["bib_code", "年月"])

    y2025["series"] = y2025["书名"].map(series_name)
    series = y2025.groupby("series", as_index=False).agg(
        titles=("bib_code", "nunique"), regular=(TOP_REG, "sum"), inclusive=(TOP_INC, "sum"), best_rank=("名次", "min")
    )
    series = series[series["series"] != "其他单书"].sort_values("regular", ascending=False)

    edition_groups = yearly_top.groupby("书名")["bib_code"].nunique()
    multi_titles = edition_groups[edition_groups > 1].index
    edition_rows = yearly_top[yearly_top["书名"].isin(multi_titles)].copy()
    edition_summary = edition_rows.groupby("书名", as_index=False).agg(
        editions=("bib_code", "nunique"), regular=(TOP_REG, "sum"), best_rank=("名次", "min")
    ).sort_values(["editions", "regular"], ascending=[False, False]).head(12)

    selected = []
    monthly_cover_pool = monthly_top.sort_values(["名次", "年月"]).drop_duplicates("bib_code")
    for frame in [y2025.head(80), persistent.head(35), rank_pair.sort_values("rank_change", ascending=False).head(30), monthly_cover_pool]:
        for bib in frame["bib_code"].astype(str):
            if bib not in selected and (image_dir / f"{bib}.jpg").exists():
                selected.append(bib)
            if len(selected) >= 1440:
                break
        if len(selected) >= 1440:
            break
    atlas = build_atlas(image_dir, selected, output)

    books = pd.concat([monthly_top, yearly_top], ignore_index=True).drop_duplicates("bib_code").set_index("bib_code")
    atlas_books = []
    for bib in selected:
        row = books.loc[bib]
        if isinstance(row, pd.DataFrame):
            row = row.iloc[0]
        info = atlas["items"][bib]
        atlas_books.append({
            "bib": bib,
            "title": row.get("书名"),
            "author": row.get("作者"),
            "publisher": row.get("出版社"),
            "clc": row.get("中图分类号"),
            "category": str(row.get("中图分类号") or "?")[:1],
            "slot": info["slot"],
            "col": info["col"],
            "row": info["row"],
        })

    special = monthly_cls[monthly_cls["一级大类"].isna()].groupby("中图3级类号", as_index=False).agg(
        regular=(REG, "sum"), inclusive=(INC, "sum")
    ).sort_values("regular", ascending=False)
    special["share"] = special["regular"] / monthly_cls[REG].sum()

    top_share = []
    total_map = totals.set_index("year")["regular"].to_dict()
    for year, group in yearly_top.groupby("年份"):
        top_share.append({
            "year": int(year),
            "top300_regular": int(group[TOP_REG].sum()),
            "all_regular": int(total_map.get(year, 0)),
            "share": float(group[TOP_REG].sum() / total_map.get(year, 1)),
        })

    payload = {
        "meta": {
            "title": "上海阅读脉搏 2025",
            "subtitle": "从 5,205 万次借阅与 1,440 张热门封面，看见城市阅读的节律",
            "coverage": "2024-01—2026-08-17",
            "months": int(monthly["年月"].nunique()),
            "sourceRows": int(len(monthly_cls) + len(monthly_top) + len(yearly_cls) + len(yearly_top)),
            "partialMonth": "2026-08",
            "generatedFrom": workbook.name,
        },
        "totals": records(totals),
        "monthly": records(monthly.rename(columns={"年月": "month"})),
        "categories": records(wide.rename(columns={"一级大类": "code", "一级大类名称": "name", 2024: "y2024", 2025: "y2025", 2026: "y2026"})),
        "heatmap": {
            "months": list(heat.columns),
            "rows": [{"code": code, "values": clean(heat.loc[code].tolist())} for code in heat.index],
        },
        "l3Growth": records(l3_sig.sort_values("growth", ascending=False).head(12).rename(columns={"中图3级类号": "code", "一级大类名称": "parent", "该类代表书(窗口内借阅最多)": "representative", 2024: "y2024", 2025: "y2025"})),
        "l3Decline": records(l3_sig.sort_values("growth").head(12).rename(columns={"中图3级类号": "code", "一级大类名称": "parent", "该类代表书(窗口内借阅最多)": "representative", 2024: "y2024", 2025: "y2025"})),
        "rankPairs": records(rank_pair.sort_values("rank_change", ascending=False).head(24)),
        "rankFlows": records(flows.rename(columns={"年月": "month", "书名": "title", "名次": "rank", TOP_REG: "regular"})),
        "series": records(series),
        "editions": records(edition_summary),
        "top2025": records(y2025.head(60).rename(columns={"书名": "title", "作者": "author", "出版社": "publisher", "中图分类号": "clc", "名次": "rank", TOP_REG: "regular", TOP_INC: "inclusive"})),
        "topShare": clean(top_share),
        "special": records(special),
        "atlas": {k: v for k, v in atlas.items() if k != "items"},
        "books": clean(atlas_books),
        "quality": {
            "monthlyCategoryRows": int(len(monthly_cls)),
            "monthlyTopRows": int(len(monthly_top)),
            "yearlyCategoryRows": int(len(yearly_cls)),
            "yearlyTopRows": int(len(yearly_top)),
            "uniqueMonthlyTopBooks": int(monthly_top["bib_code"].nunique()),
            "uniqueAnnualTopBooks": int(yearly_top["bib_code"].nunique()),
            "coverMatched": len(selected),
            "availableCovers": len(list(image_dir.glob("*.jpg"))) - int((image_dir / "_sample_contact_sheet.jpg").exists()),
            "multiEditionTitles": int(len(multi_titles)),
        },
    }

    output.mkdir(parents=True, exist_ok=True)
    (output / "report.json").write_text(json.dumps(clean(payload), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {output / 'report.json'}")
    print(f"Wrote {output / 'cover-atlas.webp'}")


if __name__ == "__main__":
    main()
