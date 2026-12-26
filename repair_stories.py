#!/usr/bin/env python3
"""Fill in missing metadata on converted stories without touching their text.

Restores source URLs, categories and dates, then makes permalinks unique.
Safe to re-run: stories that are already complete are left alone.
"""

import glob
import os
import re
from collections import Counter

import yaml

from convert_to_markdown import find_date_fields, load_url_map, read_html
from extract_urls import load_json
from story_categories import categories_for
from story_slugs import permalink_key, read_front_matter, repair

CONTENT_DIR = "website/content/stories"
PLACEHOLDER_URL = "https://grometsplaza.net/"


def main():
    url_map = {name[: -len(".html")]: u for name, u in load_url_map().items()}
    site_mapping = load_json("story_site_mapping.json", {})
    counts = Counter()

    for path in glob.glob(os.path.join(CONTENT_DIR, "[0-9a-f]*.md")):
        hash_name = os.path.basename(path)[:-3]
        metadata = read_front_matter(path)
        added = {}

        url = metadata.get("original_url", PLACEHOLDER_URL)
        if url == PLACEHOLDER_URL and hash_name in url_map:
            url = added["original_url"] = url_map[hash_name]

        if not metadata.get("categories"):
            categories = categories_for(url, site_mapping)
            if categories:
                added["categories"] = categories

        html_path = os.path.join("stories", hash_name + ".html")
        if not metadata.get("date") and os.path.exists(html_path):
            date_fields = find_date_fields(read_html(html_path))
            if date_fields:
                added.update(date_fields)
                # Dating a story moves its page, so redirect from the undated URL
                if not metadata.get("slug"):
                    added["aliases"] = [f"/stories/1/01/01/{permalink_key(metadata)[1]}/"]

        if not added:
            continue
        counts.update(added.keys())

        with open(path, "r", encoding="utf-8", newline="") as f:
            text = f.read()
        end = text.index("\n---\n", 3) + 1
        header = text[:end]
        if "original_url" in added:
            header = re.sub(r"(?m)^original_url: .*\n", "", header)
        if "categories" in added:
            header = re.sub(r"(?m)^subcategory: .*\n", "", header)
        header += yaml.dump(added, sort_keys=False, allow_unicode=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(header + text[end:])

    for field, count in counts.items():
        print(f"Added {field} to {count} stories.")
    print(f"Added slugs to {repair(CONTENT_DIR, url_map)} stories.")


if __name__ == "__main__":
    main()
