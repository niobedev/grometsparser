#!/usr/bin/env python3
import json
import hashlib
import os
import sys
import subprocess
import traceback
from datetime import datetime
from bs4 import BeautifulSoup

import http_client


# Exit codes, read by hourly-sync.yml and docker-run-quick.sh
EXIT_NO_CHANGES = 0
EXIT_NEW_STORIES = 1
EXIT_ERROR = 2


def url_to_filename(url):
    """Convert URL to filename using the same method as download_stories.py"""
    hash_obj = hashlib.md5(url.encode("utf-8"))
    return hash_obj.hexdigest()


def get_existing_stories():
    """Get set of existing story filenames"""
    stories_dir = "stories"
    existing = set()

    if os.path.exists(stories_dir):
        for filename in os.listdir(stories_dir):
            if filename.endswith(".html"):
                existing.add(filename)

    return existing


def extract_updates_from_main_page():
    """Extract story URLs from the Updates section on main.html"""
    print("Fetching main page...")

    try:
        response = http_client.get("https://grometsplaza.net/main.html")
        response.raise_for_status()
    except Exception as e:
        print(f"Error fetching main page: {e}")
        return None

    soup = BeautifulSoup(response.text, "html.parser")

    # Find the updates section
    updates_dl = soup.find("dl", {"class": "updates"})
    if not updates_dl:
        print("Could not find updates section on main page")
        return None

    stories = []

    # Extract all story links from the updates section
    for a_tag in updates_dl.find_all("a", {"class": "newstory"}):
        href = a_tag.get("href")
        if not href:
            continue

        # Skip if it's not a story URL
        if not (href.endswith(".html") or "/stories/" in href):
            continue

        # Get story details
        title_span = a_tag.find("span", {"class": "title"})
        author_span = a_tag.find("span", {"class": "author"})
        site_span = a_tag.find("span", {"class": "site"})

        title = title_span.get_text(strip=True) if title_span else "Unknown"
        author = author_span.get_text(strip=True) if author_span else "Unknown"
        site = site_span.get_text(strip=True) if site_span else "Unknown"

        # Normalize URL
        if href.startswith("/"):
            href = "https://grometsplaza.net" + href
        elif not href.startswith("http"):
            href = "https://grometsplaza.net/" + href

        stories.append({"url": href, "title": title, "author": author, "site": site})

    return stories


def add_new_urls_to_file(new_stories):
    """Add new story URLs to story_urls.json (avoiding duplicates)"""
    new_urls = [story["url"] for story in new_stories]

    # Load existing URLs if file exists
    existing_urls = []
    if os.path.exists("story_urls.json"):
        try:
            with open("story_urls.json", "r") as f:
                existing_urls = json.load(f)
        except Exception as e:
            print(f"Warning: Could not read existing story_urls.json: {e}")

    # Combine and deduplicate
    all_urls = existing_urls + [url for url in new_urls if url not in existing_urls]

    # Write back
    with open("story_urls.json", "w") as f:
        json.dump(all_urls, f, indent=2)

    print(f"Updated story_urls.json with {len(new_urls)} new URLs")


def is_converted(story):
    name = url_to_filename(story["url"])
    return os.path.exists(f"website/content/stories/{name}.md")


def run_command(cmd, cwd=None):
    """Run a shell command and return result"""
    result = subprocess.run(
        cmd,
        cwd=cwd,
        shell=True,
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout, result.stderr


def main():
    print("=" * 60)
    print("Gromet's Plaza Quick Sync - Updates Section")
    print("=" * 60)
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Get existing stories
    existing_stories = get_existing_stories()
    print(f"Found {len(existing_stories)} existing stories")

    # Extract updates from main page
    updates = extract_updates_from_main_page()
    if updates is None:
        return EXIT_ERROR
    if not updates:
        print("Updates section is empty")
        return EXIT_NO_CHANGES

    print(f"Found {len(updates)} stories in updates section")

    # Filter out existing stories
    new_stories = []
    for story in updates:
        filename = url_to_filename(story["url"]) + ".html"
        if filename not in existing_stories:
            new_stories.append(story)

    if not new_stories:
        print("No new stories found in updates section")
        return EXIT_NO_CHANGES

    print(f"Found {len(new_stories)} new stories to download")

    # Show new stories
    print("\nNew stories:")
    for story in new_stories:
        print(f"  - {story['title']} by {story['author']} ({story['site']})")

    # Add new URLs to story_urls.json
    add_new_urls_to_file(new_stories)

    # Download the new stories using existing download_stories.py
    print("\nDownloading new stories...")
    venv_python = sys.executable
    rc, stdout, stderr = run_command(f"{venv_python} download_stories.py")

    if rc != 0:
        print(f"Error downloading stories: {stderr}")
        return EXIT_ERROR

    # Convert to markdown using existing convert_to_markdown.py
    print("\nConverting to markdown...")
    rc, stdout, stderr = run_command(f"{venv_python} convert_to_markdown.py")

    if rc != 0:
        print(f"Error converting to markdown: {stderr}")
        return EXIT_ERROR

    # Only announce stories that really made it into the archive
    for story in new_stories:
        if not is_converted(story):
            print(f"Warning: {story['url']} could not be downloaded or converted")
    new_stories = [story for story in new_stories if is_converted(story)]
    if not new_stories:
        print("None of the new stories could be added")
        return EXIT_NO_CHANGES

    stories_info = []
    for story in new_stories:
        stories_info.append({
            "title": story["title"],
            "slug": url_to_filename(story["url"]),
        })

    with open("new_stories_info.json", "w") as f:
        json.dump(stories_info, f, indent=2)
    print(f"Saved {len(stories_info)} new stories info to new_stories_info.json")

    # Commit changes if any
    print("\nCommitting changes...")
    rc, stdout, stderr = run_command(
        "git add stories/ website/content/stories/ story_urls.json new_stories_info.json"
    )

    if rc == 0:
        story_list = ", ".join([story["title"] for story in new_stories[:3]])
        if len(new_stories) > 3:
            story_list += f" and {len(new_stories) - 3} more"

        commit_msg = f"Quick sync: Add new stories from updates - {story_list}"

        commit_result = subprocess.run(
            ["git", "commit", "-m", commit_msg],
            capture_output=True,
            text=True,
        )
        rc, stdout, stderr = (
            commit_result.returncode,
            commit_result.stdout,
            commit_result.stderr,
        )

        if rc == 0:
            print("Changes committed.")

            print("Pushing to origin...")
            rc, stdout, stderr = run_command("git push origin main")

            if rc == 0:
                print("Pushed to origin.")
            else:
                print(f"Warning: git push failed: {stderr}")
        elif "nothing to commit" in stdout:
            print("No changes to commit.")
        else:
            print(f"Warning: git commit failed: {stderr}")
    else:
        print(f"Warning: git add failed: {stderr}")

    print("\n" + "=" * 60)
    print("Quick sync completed successfully")
    print("=" * 60)

    return EXIT_NEW_STORIES


if __name__ == "__main__":
    try:
        exit_code = main()
    except Exception:
        # An uncaught exception would exit with 1, which means "new stories"
        traceback.print_exc()
        exit_code = EXIT_ERROR
    sys.exit(exit_code)
