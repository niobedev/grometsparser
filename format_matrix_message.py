#!/usr/bin/env python3
"""Write matrix_message.json, linking each new story to its page.

Waits for the deploy, and only links pages confirmed to be live and correct.
"""

import html
import json
import os
import sys

import story_links

STORIES_FILE = "new_stories_info.json"
OUTPUT_FILE = "matrix_message.json"
HEADING = "\U0001f195 New stories were published on Plaza!"


def build_message(stories, links):
    """Build the Matrix payload; stories missing from `links` stay plain text."""
    plain_lines = []
    html_items = []
    for story in stories:
        title = story["title"]
        url = links.get(story["slug"])
        if url:
            plain_lines.append(f"- {title}: {url}")
            html_items.append(
                f'<li><a href="{html.escape(url)}">{html.escape(title)}</a></li>'
            )
        else:
            plain_lines.append(f"- {title}")
            html_items.append(f"<li>{html.escape(title)}</li>")

    return {
        "msgtype": "m.text",
        "body": f"{HEADING}\n\n" + "\n".join(plain_lines),
        "format": "org.matrix.custom.html",
        "formatted_body": f"<b>{HEADING}</b><br><br><ul>{''.join(html_items)}</ul>",
    }


def find_links(stories, timeout):
    # A missing link must never stop the announcement itself
    try:
        permalinks = story_links.hugo_permalinks()
    except Exception as e:
        print(f"::warning::Could not get story links from Hugo: {e}")
        return {}
    wanted = {s["slug"]: permalinks[s["slug"]] for s in stories if s["slug"] in permalinks}
    return story_links.wait_until_live(wanted, timeout)


def main():
    if not os.path.exists(STORIES_FILE):
        print(f"No {STORIES_FILE} found, skipping")
        sys.exit(1)

    with open(STORIES_FILE) as f:
        stories = json.load(f)

    links = find_links(stories, timeout=int(os.environ.get("LINK_TIMEOUT", "1200")))
    for story in stories:
        if story["slug"] in links:
            print(f"{story['title']} -> {links[story['slug']]}")
        else:
            print(f"::warning::No working link for {story['title']}, sending the title only")

    with open(OUTPUT_FILE, "w") as f:
        json.dump(build_message(stories, links), f)

    print(f"Matrix message formatted: {len(stories)} stories, {len(links)} linked")


if __name__ == "__main__":
    main()
