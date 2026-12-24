#!/usr/bin/env python3
"""Validate Plane retest HTML and describe its content for API readback."""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser

HEADERS = "# 平台 优先级 问题/事件 复现步骤 当前现象 预期 影响 源码定位".split()
LEGACY_HEADERS = ["#", "端", "结论", "关键证据"]


def declared_count(text: str) -> int | None:
    direct = re.search(r"(?:最新剩余|剩余问题)\s*[:：]?\s*(\d+)\s*[个项]", text)
    if direct:
        return int(direct[1])
    grouped = re.search(r"剩余问题\s*[（(]([^()（）]+)[）)]", text)
    if grouped:
        counts = re.findall(r"(\d+)\s*项", grouped[1])
        if counts:
            return sum(map(int, counts))
    if re.search(r"剩余问题\s*[:：]\s*无", text):
        return 0
    return None


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]
    preceding_text: str

    @property
    def row_ids(self) -> list[str]:
        return [row[0].strip() for row in self.rows if row and row[0].strip()]


def normalized(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


class Comment(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.tables: list[Table] = []
        self.links: list[str] = []
        self.mentions: list[tuple[str, str]] = []
        self._outside: list[str] = []
        self._rows: list[list[str]] | None = None
        self._row: list[str] = []
        self._cell: list[str] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "table":
            self._rows = []
        elif tag == "tr":
            self._row = []
        elif tag in {"td", "th"}:
            self._cell = []
        elif tag == "a":
            self.links.append(attr.get("href", ""))
        elif tag == "mention-component":
            self.mentions.append((attr.get("entity_identifier", ""), attr.get("label", "")))
        elif tag in {"br", "p", "div"}:
            self.handle_data(" ")

    def handle_data(self, data):
        if self._rows is None:
            self._outside.append(data)
        else:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"}:
            self._row.append(normalized(self._cell))
        elif tag == "tr" and self._rows is not None:
            self._rows.append(self._row)
        elif tag == "table" and self._rows is not None:
            header, *rows = self._rows or [[]]
            self.tables.append(Table(header, rows, normalized(self._outside)))
            self._outside = []
            self._rows = None

    @property
    def outside_text(self) -> str:
        return " ".join([t.preceding_text for t in self.tables] + [normalized(self._outside)])

    def validate(self, required: bool) -> dict | None:
        count = declared_count(self.outside_text)
        known_header = any(t.header in (HEADERS, LEGACY_HEADERS) for t in self.tables)
        if count is None and not required and not known_header:
            return None  # Ordinary issue discussion.
        if count is None:
            raise ValueError("复测评论缺少剩余项计数")
        if count > 0 and len(self.tables) != 1:
            raise ValueError("每条复测评论必须只包含该工单的一张 9 列问题表")
        if count == 0 and self.tables:
            raise ValueError("零剩余复测评论不应包含空表")
        ids = set()
        for table in self.tables:
            if table.header != HEADERS:
                raise ValueError("复测评论表头必须是 " + " | ".join(HEADERS))
            for row in table.rows:
                if len(row) != len(HEADERS) or not all(row):
                    raise ValueError(f"每个问题须填写九列，检查行 {row[:1]}")
                number, platform, priority = row[:3]
                if not re.fullmatch(r"[1-9]\d*", number) or number in ids:
                    raise ValueError(f"报告行号缺失或重复：{number}")
                if platform not in {"Android", "iOS", "服务端", "双端", "通用"} or not re.fullmatch(r"P[0-3]", priority):
                    raise ValueError(f"第 {number} 行的平台或单项优先级无效")
                ids.add(number)
        if count != len(ids):
            raise ValueError(f"声明剩余 {count} 项，实际 {len(ids)} 行")
        return dict(count=count, tables=[(t.header, t.rows) for t in self.tables],
                    links=self.links, mentions=self.mentions, notes=self.outside_text.strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--required", action="store_true")
    args = parser.parse_args()
    try:
        result = Comment(sys.stdin.read()).validate(args.required)
    except ValueError as error:
        sys.exit(str(error))
    if result is not None:
        print(json.dumps(result, ensure_ascii=False))
