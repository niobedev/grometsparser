import os
import re
import yaml
from datetime import datetime
from bs4 import BeautifulSoup, UnicodeDammit
from markdownify import markdownify as md
import glob
import argparse
import hashlib
import json

from story_categories import categories_for
from story_slugs import SlugRegistry, read_front_matter, source_order


def url_to_filename(url):
    hash_obj = hashlib.md5(url.encode("utf-8"))
    return hash_obj.hexdigest()


def find_date(html):
    """Find the dd.mm.yy publication date printed near the end of a page."""
    pattern = r"(?<![\d./-])(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?![\d./-])"
    for day, month, year in reversed(re.findall(pattern, html[-2000:])):
        year = int(year)
        if year < 100:
            year += 2000 if year < 50 else 1900
        try:
            date = datetime(year, int(month), int(day))
        except ValueError:
            continue
        if datetime(1995, 1, 1) <= date <= datetime.now():
            return date
    return None


def find_date_fields(html):
    """Front matter date: the printed date, else just the copyright year."""
    date = find_date(html)
    if date:
        return {"date": date}
    text = re.sub(r"<[^>]+>", " ", html)
    year = re.search(r"Copyright\s+((?:19|20)\d\d)\b", text) or re.search(
        r"copyright\D{0,40}((?:19|20)\d\d)", html, re.IGNORECASE
    )
    if year and 1995 <= int(year.group(1)) <= datetime.now().year:
        return {"date": datetime(int(year.group(1)), 1, 1), "date_precision": "year"}
    return {}


def parse_special_header(soup, metadata):
    """Halloween specials use a table layout without the usual h1/h3 header."""
    title = soup.find(class_="story2r") or soup.find("title")
    if title and title.get_text(strip=True):
        text = title.get_text(" ", strip=True).split(" | ")[0]
        metadata["title"] = re.sub(r"\s+", " ", text)

    author = soup.find("meta", attrs={"name": "author"})
    if author and author.get("content", "").strip():
        metadata["authors"] = [author["content"].strip()]

    codes = soup.find(string=re.compile(r"^\s*Storycodes:"))
    if codes:
        metadata["tags"] = [
            re.sub(r"\s+", " ", code).strip().replace("/", "-")
            for code in codes.parent.get_text().split("Storycodes:", 1)[1].split(";")
            if code.strip()
        ]


def find_content(soup, html):
    """Locate the element holding the story text."""
    content = soup.find("div", id="main", class_="storym") or soup.find(
        "div", class_="storym"
    )

    # Specials: the story is the wordiest table cell (story cells may nest tables)
    if not soup.find("h1"):
        cells = [
            td
            for td in soup.find_all("td")
            if not td.find("td") or "storym" in td.get("class", [])
        ]
        cell = max(cells, key=lambda td: len(td.get_text()), default=None)
        if cell and (not content or len(cell.get_text()) > len(content.get_text())):
            return cell

    # Stray closing tags can end the story div early, and one layout has no such
    # div at all. Then take everything between the header and the footer instead.
    start = re.search(r"<div[^>]*storym[^>]*>|<!-- story goes here -->", html)
    footers = list(re.finditer(r"<div[^>]*story1c[^>]*>", html))
    if start and footers and footers[-1].start() > start.end():
        between = BeautifulSoup(html[start.end() : footers[-1].start()], "html.parser")
        length = len(content.get_text()) if content else 0
        if len(between.get_text()) > length * 1.1 + 600:
            return between
    return content


def parse_story(html, url, site_mapping=None):
    try:
        return parse_story_html(html, url, site_mapping)
    except RecursionError:
        # Hundreds of unclosed <p> tags nest too deeply to walk, so close them
        html = re.sub(r"<p\b", "</p><p", html, flags=re.IGNORECASE)
        return parse_story_html(html, url, site_mapping)


def parse_story_html(html, url, site_mapping=None):
    soup = BeautifulSoup(html, "html.parser")

    metadata = {}
    metadata["original_url"] = url

    categories = categories_for(url, site_mapping or {})
    if categories:
        metadata["categories"] = categories

    title = soup.find("h1")
    if title:
        metadata["title"] = title.get_text(strip=True)

    author_elem = soup.find("h3", id="author")
    if author_elem:
        author_link = author_elem.find("a")
        if author_link:
            metadata["authors"] = [author_link.get_text(strip=True)]
        else:
            metadata["authors"] = [
                author_elem.get_text(strip=True).replace("by ", "").strip()
            ]

    storycodes_div = soup.find("div", id="forum")
    if storycodes_div and "Storycodes:" in storycodes_div.get_text():
        storycodes_text = storycodes_div.get_text(strip=True)
        match = re.search(r"Storycodes:\s*(.+)", storycodes_text)
        if match:
            codes = match.group(1)
            tags = [
                tag.strip().replace("/", "-") for tag in codes.split(";") if tag.strip()
            ]
            metadata["tags"] = tags

    if not title:
        parse_special_header(soup, metadata)

    content_div = find_content(soup, html)
    if content_div:
        import copy

        content_copy = copy.copy(content_div)
        if content_copy.name == "td":
            content_copy.name = "div"  # or it becomes a one-cell Markdown table

        for br in content_copy.find_all("br"):
            # The parser can nest following text inside a malformed <br>; keep it
            br.insert_before("\n")
            br.unwrap()

        content_html = str(content_copy)

        date_elem = content_div.find_next_sibling("p")
        if date_elem:
            date_text = date_elem.get_text(strip=True)
            date_match = re.search(r"(\d{2})\.(\d{2})\.(\d{2,4})", date_text)
            if date_match:
                day = date_match.group(1)
                month = date_match.group(2)
                year = date_match.group(3)
                if len(year) == 2:
                    year_full = "20" + year if int(year) < 50 else "19" + year
                else:
                    year_full = year
                metadata["date"] = datetime(int(year_full), int(month), int(day))
    else:
        content_html = ""

    story_markdown = md(content_html, heading_style="ATX")

    story_markdown = re.sub(
        r"(\n|^)[\*_]*(\s*)\*\*Author\'s Note:?\*\*\s*",
        r"\1_**Author\'s Note:** _",
        story_markdown,
    )
    story_markdown = re.sub(
        r"\*\*\*([^*]+)\*\*(.+?)\*", r"_**\1**\2_", story_markdown, flags=re.DOTALL
    )
    story_markdown = re.sub(r"[ \t]+$", "", story_markdown, flags=re.MULTILINE)

    def fix_italics(match):
        content = match.group(1)
        content = content.strip()
        if "\n\n" in content:
            paragraphs = content.split("\n\n")
            return "\n\n".join([f"_{p.strip()}_" for p in paragraphs if p.strip()])
        return f"_{content}_"

    story_markdown = re.sub(r"_(.+?)_", fix_italics, story_markdown, flags=re.DOTALL)
    story_markdown = re.sub(r"\|[\s\|-]*\n", "", story_markdown)
    story_markdown = re.sub(r"\n{3,}", "\n\n", story_markdown)
    story_markdown = re.sub(r"[ \t]+$", "", story_markdown, flags=re.MULTILINE)
    story_markdown = story_markdown.strip()

    date_match = re.search(r"(\d{2})\.(\d{2})\.(\d{2,4})\s*$", story_markdown)
    if date_match:
        day = int(date_match.group(1))
        month = int(date_match.group(2))
        year = date_match.group(3)
        if 1 <= day <= 31 and 1 <= month <= 12:
            if len(year) == 2:
                year_full = "20" + year if int(year) < 50 else "19" + year
            else:
                year_full = year
            date_obj = datetime(int(year_full), month, day)
            metadata["date"] = date_obj
            story_markdown = re.sub(
                r"\n*\d{2}\.\d{2}\.\d{2,4}\s*$", "", story_markdown
            ).strip()

    story_markdown = re.sub(
        # Bounded, because stories themselves can contain "You can also"
        r"You can also(?:(?!\n\n|You can also).){0,250}?Plaza Forum(?:<\/a>)?\s*",
        "",
        story_markdown,
        flags=re.DOTALL,
    ).strip()

    story_markdown = re.sub(r"\]\(#forum\)", "", story_markdown).strip()

    if "date" not in metadata:
        metadata.update(find_date_fields(html))

    return metadata, story_markdown


def read_html(filepath):
    """Read a saved page, handling the archive's mix of encodings."""
    with open(filepath, "rb") as f:
        raw_html = f.read()

    encoding = UnicodeDammit(raw_html, is_html=True).original_encoding
    if encoding and encoding.lower() in ["iso-8859-1", "latin-1"]:
        encoding = "cp1252"

    try:
        html_text = raw_html.decode(encoding or "utf-8", errors="replace")
    except LookupError:
        html_text = raw_html.decode("utf-8", errors="replace")
    return html_text.replace("\x00", "")


def load_url_map():
    """Map each raw HTML filename to its source URL."""
    if not os.path.exists("story_urls.json"):
        return {}
    with open("story_urls.json", "r") as f:
        return {url_to_filename(u) + ".html": u for u in json.load(f)}


def convert_all_stories(force=False):
    source_dir = "stories"
    target_dir = "website/content/stories"
    os.makedirs(target_dir, exist_ok=True)

    url_map = load_url_map()

    site_mapping = {}
    if os.path.exists("story_site_mapping.json"):
        with open("story_site_mapping.json", "r") as f:
            site_mapping = json.load(f)

    # Pages without a story URL are the source site's menus, not stories
    html_files = [
        path
        for path in glob.glob(os.path.join(source_dir, "*.html"))
        if os.path.basename(path) in url_map
    ]

    # Filter out already converted files unless force=True
    files_to_convert = []
    for filepath in html_files:
        filename = os.path.basename(filepath)
        hash_name = filename.replace(".html", "")
        target_path = os.path.join(target_dir, hash_name + ".md")

        if force or not os.path.exists(target_path):
            files_to_convert.append(filepath)

    # Convert chapters in order so the first one gets the plain URL
    files_to_convert.sort(
        key=lambda p: source_order(url_map.get(os.path.basename(p), ""))
    )
    slugs = SlugRegistry(target_dir) if files_to_convert else None

    print(
        f"Converting {len(files_to_convert)} HTML stories to Markdown (out of {len(html_files)} total)..."
    )

    for i, filepath in enumerate(files_to_convert, 1):
        filename = os.path.basename(filepath)
        hash_name = filename.replace(".html", "")
        target_path = os.path.join(target_dir, hash_name + ".md")

        print(
            f"[{i}/{len(files_to_convert)}] Converting {filename}...",
            end="\r",
            flush=True,
        )

        try:
            html_text = read_html(filepath)
            url = url_map[filename]
            metadata, content = parse_story(html_text, url, site_mapping)

            if "title" not in metadata:
                metadata["title"] = "Untitled"

            if os.path.exists(target_path):
                aliases = read_front_matter(target_path).get("aliases")
                if aliases:
                    metadata["aliases"] = aliases

            slug = slugs.assign(hash_name, metadata)
            if slug:
                metadata["slug"] = slug

            yaml_header = yaml.dump(metadata, sort_keys=False, allow_unicode=True)

            with open(target_path, "w", encoding="utf-8") as f:
                f.write("---\n")
                f.write(yaml_header)
                f.write("---\n\n")
                f.write(content)
                f.write("\n")

        except Exception as e:
            print(f"\nError converting {filename}: {e}")

    print(f"\nFinished converting {len(html_files)} stories.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert HTML stories to Markdown.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force conversion of all stories, even if already converted.",
    )
    args = parser.parse_args()

    convert_all_stories(force=args.force)
