#!/usr/bin/env python3
"""Check outgoing Plane text against user-configured product display names."""
import argparse
import json
import re
import sys
from html.parser import HTMLParser

from plane_config import get_settings, is_placeholder, product_display

URL = re.compile(r"https?://[A-Za-z0-9_./?&=%#~:@!$*+,'();-]+", re.I)


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_endtag(self, tag):
        self.handle_starttag(tag, ())

    def handle_data(self, text):
        self.parts.append(text)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "div", "br", "th", "td", "li", "tr"}:
            self.parts.append(" ")


def _forbidden_pattern(name):
    return re.compile(
        r"(?<![A-Za-z0-9_./])" + re.escape(name) + r"(?![A-Za-z0-9_]|[.][A-Za-z0-9_])",
        re.I,
    )


def check_display_name(field, value):
    settings = get_settings()
    products = product_display(settings)
    raw_forbidden = settings.get("PLANE_FORBIDDEN_PRODUCT_NAMES", "")
    forbidden = [item.strip() for item in raw_forbidden.split(",") if item.strip() and not is_placeholder(item)]
    if not forbidden:
        return
    if field.endswith("_html"):
        parser = VisibleText()
        parser.feed(value)
        parser.close()
        value = "".join(parser.parts)
    visible = URL.sub(" ", value)
    for name in forbidden:
        if _forbidden_pattern(name).search(visible):
            if products:
                raise ValueError(
                    f"{field} 中出现配置禁止的产品名称，请使用 {products}，修正草稿后再发送。"
                )
            raise ValueError(f"{field} 中出现配置禁止的产品名称，修正草稿后再发送。")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--comment-html", action="store_true", help="read comment HTML directly from stdin")
    args = cli.parse_args()
    if args.comment_html:
        check_display_name("comment_html", sys.stdin.read())
    else:
        payload = json.load(sys.stdin)
        for field in ("name", "description_html", "comment_html"):
            if field in payload:
                check_display_name(field, payload[field])


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
