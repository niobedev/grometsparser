"""Keep story permalinks unique.

Hugo builds story URLs from date + title, so same-day chapters sharing a title
silently overwrite each other. The first story keeps the plain URL; any later
one gets an explicit `slug` ending in part of its filename hash.

Run directly to repair existing content: python story_slugs.py
"""

import glob
import os
import re
import unicodedata

import yaml

Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def read_front_matter(path):
    """Return the parsed front matter of a Markdown file."""
    lines = []
    with open(path, "r", encoding="utf-8") as f:
        if f.readline().rstrip() != "---":
            return {}
        for line in f:
            if line.rstrip() == "---":
                break
            lines.append(line)
    return yaml.load("".join(lines), Loader=Loader) or {}


def permalink_key(metadata):
    """The (date, slug) pair Hugo would build this story's URL from."""
    title = unicodedata.normalize("NFC", str(metadata.get("title", ""))).lower()
    # Mirrors Hugo's urlize: drop most punctuation, hyphenate whitespace
    slug = re.sub(r"[^\w\s.\-/#+~]", "", title)
    slug = re.sub(r"[\s\-]+", "-", slug).strip("-")
    date = metadata.get("date")
    return (str(date)[:10] if date else "", slug)


def unique_slug(title, hash_name):
    base = re.sub(r"['’]", "", str(title).lower())
    base = re.sub(r"[\W_]+", "-", base).strip("-")
    return f"{base}-{hash_name[:8]}".lstrip("-")


def source_order(url):
    """Natural sort key, so story.html < story2.html < story10.html."""
    parts = re.split(r"(\d+)", re.sub(r"\.html?$", "", url.lower()))
    return [int(p) if i % 2 else p for i, p in enumerate(parts)]


class SlugRegistry:
    """Tracks which story owns each plain (date + title) URL."""

    def __init__(self, content_dir):
        self.owners = {}
        self.slugs = {}
        for path in sorted(glob.glob(os.path.join(content_dir, "*.md"))):
            hash_name = os.path.basename(path)[:-3]
            metadata = read_front_matter(path)
            if metadata.get("slug"):
                self.slugs[hash_name] = metadata["slug"]
            else:
                self.owners.setdefault(permalink_key(metadata), hash_name)

    def assign(self, hash_name, metadata):
        """Return the slug this story needs, or None if its plain URL is free."""
        if hash_name in self.slugs:
            return self.slugs[hash_name]
        if self.owners.setdefault(permalink_key(metadata), hash_name) == hash_name:
            return None
        slug = unique_slug(metadata.get("title", ""), hash_name)
        self.slugs[hash_name] = slug
        return slug


def repair(content_dir, url_by_hash):
    """Add slugs to existing stories whose URLs clash. Safe to re-run."""
    groups = {}
    for path in glob.glob(os.path.join(content_dir, "*.md")):
        metadata = read_front_matter(path)
        if not metadata.get("slug"):
            groups.setdefault(permalink_key(metadata), []).append((path, metadata))

    def order(item):
        hash_name = os.path.basename(item[0])[:-3]
        return source_order(url_by_hash.get(hash_name, "")), hash_name

    changed = 0
    for stories in groups.values():
        for path, metadata in sorted(stories, key=order)[1:]:
            slug = unique_slug(metadata.get("title", ""), os.path.basename(path)[:-3])
            with open(path, "r", encoding="utf-8", newline="") as f:
                text = f.read()
            end = text.index("\n---\n", 3) + 1
            line = yaml.dump({"slug": slug}, allow_unicode=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text[:end] + line + text[end:])
            changed += 1
    return changed


if __name__ == "__main__":
    from convert_to_markdown import load_url_map

    urls = {name[: -len(".html")]: url for name, url in load_url_map().items()}
    print(f"Added slugs to {repair('website/content/stories', urls)} stories.")
