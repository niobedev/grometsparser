#!/usr/bin/env python3
"""Checks that story links are real. Needs Hugo and network access.

Compares against the deployed site, so stories not deployed yet are ignored.
"""

import random
import unittest
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

import http_client
import story_links
from format_matrix_message import build_message

SITE = "https://plaza.housetoral.uk/"
SAMPLE = 25


class MessageTest(unittest.TestCase):
    def test_titles_are_links_and_escaped(self):
        stories = [{"title": 'Tom & "Jo" <3', "slug": "a"}, {"title": "Unlinked", "slug": "b"}]
        message = build_message(stories, {"a": SITE + "stories/x/"})
        self.assertIn(
            f'<li><a href="{SITE}stories/x/">Tom &amp; &quot;Jo&quot; &lt;3</a></li>',
            message["formatted_body"],
        )
        self.assertIn("<li>Unlinked</li>", message["formatted_body"])
        self.assertNotIn("View at", message["formatted_body"] + message["body"])


class LiveSiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.links = story_links.hugo_permalinks()
        index = http_client.get(SITE + "index.json")
        index.raise_for_status()
        cls.live = {urljoin(SITE, story["permalink"]) for story in index.json()}

    def test_every_deployed_story_has_a_generated_link(self):
        self.assertGreater(len(self.live), 10000)
        self.assertEqual(len(set(self.links.values())), len(self.links))
        self.assertEqual(self.live - set(self.links.values()), set())

    def test_links_open_the_right_story(self):
        deployed = {h: u for h, u in self.links.items() if u in self.live}
        # The newest, those with escaped characters or added slugs, and a random mix
        newest = sorted(deployed, key=deployed.get)[-SAMPLE:]
        escaped = [h for h, u in deployed.items() if "%" in u][:SAMPLE]
        suffixed = [h for h, u in deployed.items() if u.endswith(f"-{h[:8]}/")]
        chosen = {*newest, *escaped, *random.sample(suffixed, SAMPLE), *random.sample(list(deployed), SAMPLE)}

        def check(h):
            return story_links.is_live(deployed[h], story_links.original_url(h))

        with ThreadPoolExecutor(8) as pool:
            results = dict(zip(chosen, pool.map(check, chosen)))
        self.assertEqual([deployed[h] for h, ok in results.items() if not ok], [])

    def test_wrong_links_are_rejected(self):
        (a, url_a), (b, url_b) = list(self.links.items())[:2]
        self.assertFalse(story_links.is_live(url_a, story_links.original_url(b)))
        self.assertFalse(story_links.is_live(SITE + "stories/no-such-story/", story_links.original_url(a)))


if __name__ == "__main__":
    unittest.main()
