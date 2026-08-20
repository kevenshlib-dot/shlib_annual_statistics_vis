#!/usr/bin/env python3
"""Build a privacy-safe aggregate for the 1,000-row reader demo.

The workbook is read locally. Reader numbers, item barcodes, exact birth dates,
and row-level records are used only in memory and are never written to output.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook


CAT_NAMES = {
    "A": "马列主义、毛泽东思想、邓小平理论",
    "B": "哲学、宗教",
    "C": "社会科学总论",
    "D": "政治、法律",
    "E": "军事",
    "F": "经济",
    "G": "文化、科学、教育、体育",
    "H": "语言、文字",
    "I": "文学",
    "J": "艺术",
    "K": "历史、地理",
    "N": "自然科学总论",
    "O": "数理科学和化学",
    "P": "天文学、地球科学",
    "Q": "生物科学",
    "R": "医药、卫生",
    "S": "农业科学",
    "T": "工业技术",
    "U": "交通运输",
    "V": "航空、航天",
    "X": "环境科学、安全科学",
    "Z": "综合性图书",
}

ACTION_KEYS = {
    "常规借书": "loan",
    "网上续借": "onlineRenewal",
    "到馆续借": "deskRenewal",
    "归还": "return",
}

ACTION_LABELS = {
    "loan": "常规借书",
    "onlineRenewal": "网上续借",
    "deskRenewal": "到馆续借",
    "return": "归还",
}


def parse_datetime(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_birth(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def age_at(birth, moment):
    if not birth or not moment:
        return None
    age = moment.year - birth.year - ((moment.month, moment.day) < (birth.month, birth.day))
    return age if 0 <= age <= 110 else None


def broad_age(age):
    if age is None:
        return "unknown"
    if age <= 29:
        return "under30"
    if age <= 44:
        return "30to44"
    if age <= 59:
        return "45to59"
    return "60plus"


AGE_LABELS = {
    "under30": "29岁及以下",
    "30to44": "30-44岁",
    "45to59": "45-59岁",
    "60plus": "60岁及以上",
}


def clc_level1(value):
    match = re.search(r"[A-Z]", str(value or "").upper())
    code = match.group() if match else "unknown"
    return code if code in CAT_NAMES else "unknown"


def district(value):
    text = str(value or "")
    for name in (
        "宝山", "嘉定", "杨浦", "奉贤", "黄浦", "闵行", "徐汇", "虹口",
        "静安", "青浦", "普陀", "浦东", "长宁", "松江", "金山", "崇明",
    ):
        if name in text:
            return name
    if "上海图书馆" in text:
        return "市级馆"
    return "其他"


def hour_band(hour):
    if hour < 10:
        return "08-09"
    if hour < 12:
        return "10-11"
    if hour < 14:
        return "12-13"
    if hour < 17:
        return "14-16"
    return "17-19"


def pct(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else 0


def reader_count_band(count):
    """Return a non-exact public bucket for cross-tab reader counts."""
    if count < 5:
        return {"level": 0, "label": "少于5"}
    if count < 10:
        return {"level": 1, "label": "5-9"}
    if count < 20:
        return {"level": 2, "label": "10-19"}
    if count < 40:
        return {"level": 3, "label": "20-39"}
    return {"level": 4, "label": "40+"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    workbook = load_workbook(args.source, read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    headers = [str(value) for value in next(rows)]
    required = {
        "action_datetime", "locationname", "actionname", "ibarcode", "collectionname",
        "itypename", "call_reconst", "bib#", "hor_borrower#", "birth", "gender",
    }
    missing = required - set(headers)
    if missing:
        raise ValueError(f"Missing required fields: {sorted(missing)}")

    records = [dict(zip(headers, values)) for values in rows]
    for record in records:
        record["_datetime"] = parse_datetime(record["action_datetime"])
        record["_action"] = ACTION_KEYS.get(str(record["actionname"] or "").strip(), "other")
        record["_reader"] = str(record["hor_borrower#"] or "").strip()
        record["_age"] = broad_age(age_at(parse_birth(record["birth"]), record["_datetime"]))
        record["_category"] = clc_level1(record["call_reconst"])
        record["_district"] = district(record["locationname"])

    valid_dates = [r["_datetime"] for r in records if r["_datetime"]]
    loans = [r for r in records if r["_action"] == "loan"]
    renewals = [r for r in records if r["_action"] in {"onlineRenewal", "deskRenewal"}]

    action_counts = Counter(r["_action"] for r in records)
    actions = []
    for key in ("loan", "onlineRenewal", "deskRenewal", "return"):
        actions.append({
            "key": key,
            "label": ACTION_LABELS[key],
            "events": action_counts[key],
        })

    reader_age = {}
    reader_gender = {}
    reader_loan_counts = Counter()
    age_loan_events = Counter()
    age_renewal_events = Counter()
    for record in loans:
        reader = record["_reader"]
        if reader:
            reader_age.setdefault(reader, record["_age"])
            gender = str(record["gender"] or "").strip()
            reader_gender.setdefault(reader, gender if gender in {"男", "女"} else "unknown")
            reader_loan_counts[reader] += 1
        age_loan_events[record["_age"]] += 1
    for record in renewals:
        age_renewal_events[record["_age"]] += 1

    age_reader_counts = Counter(reader_age.values())
    age_bands = []
    for key in AGE_LABELS:
        age_bands.append({
            "key": key,
            "label": AGE_LABELS[key],
            "activeReaders": age_reader_counts[key],
            "loanEvents": age_loan_events[key],
            "renewalEvents": age_renewal_events[key],
        })

    known_age_readers = sum(row["activeReaders"] for row in age_bands)
    gender_counts = Counter(reader_gender.values())
    gender = [
        {"key": "male", "label": "男", "activeReaders": gender_counts["男"]},
        {"key": "female", "label": "女", "activeReaders": gender_counts["女"]},
    ]

    month_counts = defaultdict(Counter)
    for record in records:
        if record["_datetime"]:
            month_counts[record["_datetime"].strftime("%Y-%m")][record["_action"]] += 1
    months = []
    for month in sorted(month_counts):
        row = month_counts[month]
        months.append({
            "month": month,
            "loan": row["loan"],
            "renewal": row["onlineRenewal"] + row["deskRenewal"],
            "return": row["return"],
        })

    hour_counts = Counter()
    weekday_counts = Counter()
    for record in loans:
        if not record["_datetime"]:
            continue
        hour_counts[hour_band(record["_datetime"].hour)] += 1
        weekday_counts["一二三四五六日"[record["_datetime"].weekday()]] += 1

    category_events = Counter(r["_category"] for r in loans if r["_category"] != "unknown")
    category_readers = defaultdict(set)
    age_category_readers = defaultdict(set)
    for record in loans:
        category = record["_category"]
        reader = record["_reader"]
        if category == "unknown" or not reader:
            continue
        category_readers[category].add(reader)
        if record["_age"] in AGE_LABELS:
            age_category_readers[(record["_age"], category)].add(reader)
    top_categories = [code for code, _ in category_events.most_common(10)]
    categories = []
    for code in top_categories:
        bucket = reader_count_band(len(category_readers[code]))
        row = {
            "code": code,
            "name": CAT_NAMES[code],
            "loanEvents": category_events[code],
            "readerLevel": bucket["level"],
            "readerBand": bucket["label"],
        }
        categories.append(row)

    cells = []
    for age_key in AGE_LABELS:
        for code in top_categories:
            bucket = reader_count_band(len(age_category_readers[(age_key, code)]))
            cells.append({
                "age": age_key,
                "category": code,
                "readerLevel": bucket["level"],
                "readerBand": bucket["label"],
            })

    district_events = Counter(r["_district"] for r in loans)
    region_rows = []
    grouped_other = 0
    for name, count in district_events.most_common():
        if count >= 20 and name != "市级馆":
            region_rows.append({"name": name, "loanEvents": count})
        else:
            grouped_other += count
    if grouped_other:
        region_rows.append({"name": "市级馆及其他网点", "loanEvents": grouped_other})

    branch_events = Counter(str(r["locationname"] or "").strip() for r in loans)
    branches = []
    branch_other = 0
    for name, count in branch_events.most_common():
        if len(branches) < 5 and count >= 20:
            branches.append({"name": name, "loanEvents": count})
        else:
            branch_other += count
    if branch_other:
        branches.append({"name": "其他23个网点", "loanEvents": branch_other})

    bib_values = [r["bib#"] for r in records]
    bib_transitions = 1 + sum(a != b for a, b in zip(bib_values, bib_values[1:]))
    bib_nondescending = all(a <= b for a, b in zip(bib_values, bib_values[1:]))
    publication_decades = Counter()
    for record in loans:
        match = re.search(r"(19|20)\d{2}", str(record.get("pubdate") or ""))
        publication_decades[f"{match.group()[:3]}0年代" if match else "未知"] += 1

    item_nonempty = sum(bool(str(r["ibarcode"] or "").strip()) for r in records)
    birth_nonempty = sum(parse_birth(r["birth"]) is not None for r in records)
    gender_nonempty = sum(str(r["gender"] or "").strip() in {"男", "女"} for r in records)
    isbn_nonempty = sum(bool(str(r.get("ISBN") or "").strip()) for r in records)

    output = {
        "meta": {
            "title": "2026借阅数据 · 1000条样本实验室",
            "source": args.source.name,
            "periodStart": min(valid_dates).strftime("%Y-%m-%d"),
            "periodEnd": max(valid_dates).strftime("%Y-%m-%d"),
            "sampleEvents": len(records),
            "sampleScope": "按书目编号排序截取的探索性样本，不代表全馆或全市",
            "publicFields": "仅含聚合统计，不含读者号、册条码、完整出生日期或行级记录",
        },
        "summary": {
            "activeReaders": len({r["_reader"] for r in records if r["_reader"]}),
            "loanReaders": len(reader_age),
            "distinctBibs": len({r["bib#"] for r in records}),
            "servicePoints": len({str(r["locationname"] or "").strip() for r in records}),
            "regularLoans": len(loans),
            "renewalActions": len(renewals),
            "returns": action_counts["return"],
        },
        "actions": actions,
        "age": {
            "bands": age_bands,
            "knownReaderCoverage": pct(known_age_readers, len(reader_age)),
            "note": "年龄由出生日期与业务发生日计算；低频年龄段已合并，小样本未知项不单列。",
        },
        "gender": {
            "groups": gender,
            "knownReaderCoverage": pct(sum(r["activeReaders"] for r in gender), len(reader_gender)),
            "note": "未知性别小样本不单列。",
        },
        "timeline": {
            "months": months,
            "hourBands": [{"label": label, "loanEvents": hour_counts[label]} for label in ("08-09", "10-11", "12-13", "14-16", "17-19")],
            "weekdays": [{"label": label, "loanEvents": weekday_counts[label]} for label in "一二三四五六日"],
        },
        "categories": categories,
        "ageCategory": {
            "ageBands": [{"key": key, "label": label} for key, label in AGE_LABELS.items()],
            "categories": top_categories,
            "cells": cells,
            "privacyRule": "交叉单元仅显示人数区间，不公开精确小样本数",
            "metric": "常规借书中的去重活跃读者人数区间",
        },
        "regions": {
            "districts": region_rows,
            "branches": branches,
            "meaning": "业务发生网点，不是读者居住地或户籍地",
        },
        "quality": {
            "birthCoverage": pct(birth_nonempty, len(records)),
            "genderCoverage": pct(gender_nonempty, len(records)),
            "itemCoverage": pct(item_nonempty, len(records)),
            "isbnCoverage": pct(isbn_nonempty, len(records)),
            "bibRuns": bib_transitions,
            "bibSorted": bib_nondescending,
            "publicationDecades": [{"label": key, "events": value} for key, value in publication_decades.items()],
            "warnings": [
                "样本按 bib# 连续分组并升序排列，不是随机抽样。",
                "常规借书样本的出版年份全部集中在1980年代，主题与读者结构存在显著选择偏差。",
                "网点分布高度集中，只适合演示，不用于推断全市阅读结构。",
                "业务动作是事件构成，不能直接解释为一次借阅的完整生命周期或续借概率。",
            ],
        },
    }

    serialized = json.dumps(output, ensure_ascii=False, indent=2)
    forbidden = ("hor_borrower", "ibarcode", '"birth"', "action_location", "bookname")
    if any(term in serialized for term in forbidden):
        raise AssertionError("Sensitive or row-level fields leaked into public aggregate")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(serialized + "\n", encoding="utf-8")
    print(f"Wrote privacy-safe aggregate: {args.output}")


if __name__ == "__main__":
    main()
