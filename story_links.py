"""Real website addresses of stories, taken from Hugo rather than guessed.

A story's URL comes from its page title, date, slug and Hugo's own rules, and
the title announced in the Updates section often differs from the page title.
So ask Hugo for the URL, then check the deployed page before linking to it.
"""

import csv
import io
import os
import subprocess
import time

from bs4 import BeautifulSoup

import http_client
from story_slugs import read_front_matter

WEBSITE_DIR = "website"
STORIES_DIR = os.path.join("content", "stories")


def hugo_permalinks():
    """Map each story's filename hash to the URL Hugo publishes it at."""
    output = subprocess.run(
        ["hugo", "list", "published"],
        cwd=WEBSITE_DIR,
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ).stdout
    links = {}
    # Hugo may print warnings before the CSV
    for row in csv.DictReader(io.StringIO(output[output.index("path,"):])):
        folder, name = os.path.split(row["path"])
        if folder == STORIES_DIR and name != "_index.md":
            links[name.removesuffix(".md")] = row["permalink"]
    return links


def original_url(hash_name):
    path = os.path.join(WEBSITE_DIR, STORIES_DIR, f"{hash_name}.md")
    return read_front_matter(path).get("original_url")


def page_matches(html, url, source):
    """True if this page lives at `url` and is the story taken from `source`."""
    soup = BeautifulSoup(html, "html.parser")
    canonical = soup.find("link", rel="canonical")
    if not canonical or canonical.get("href") != url:
        return False
    meta = soup.select_one(".post-meta")
    return bool(meta and source and meta.find("a", href=source))


def is_live(url, source):
    try:
        # The query avoids a cached 404 from before the deploy
        response = http_client.get(url, params={"check": time.time_ns()})
    except Exception as e:
        print(f"Could not check {url}: {e}")
        return False
    response.encoding = "utf-8"
    return response.status_code == 200 and page_matches(response.text, url, source)


def wait_until_live(links, timeout, interval=20):
    """Return the {hash: url} entries whose live page is the right story.

    Keeps checking until all of them are up or `timeout` seconds have passed.
    """
    deadline = time.monotonic() + timeout
    pending, live = dict(links), {}
    while True:
        for hash_name, url in list(pending.items()):
            if is_live(url, original_url(hash_name)):
                live[hash_name] = pending.pop(hash_name)
        if not pending or time.monotonic() >= deadline:
            return live
        print(f"Waiting for {len(pending)} of {len(links)} stories to go live...")
        time.sleep(interval)
