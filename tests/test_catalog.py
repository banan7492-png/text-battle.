import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import StorageError, parse_character, profile_from_entry
from core.catalog import CatalogEntry
from data import GenshinApi, JsonCatalogRepository

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20

CHARACTERS = {
    "amber": {"name": "Amber", "title": "Outrider", "vision": "Pyro", "weapon": "Bow",
              "nation": "Mondstadt", "rarity": 4, "description": "Scout"},
    "albedo": {"name": "Albedo", "title": "Kreideprinz", "vision": "Geo", "weapon": "Sword",
               "nation": "Mondstadt", "rarity": 5, "description": "Alchemist"},
    "broken": {"title": "no name here"},
}


class FakeServer(BaseHTTPRequestHandler):
    hits = []

    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        FakeServer.hits.append(self.path)
        parts = self.path.strip("/").split("/")
        if parts == ["characters"]:
            self.reply(200, json.dumps(list(CHARACTERS)).encode())
        elif len(parts) == 2 and parts[1] in CHARACTERS:
            self.reply(200, json.dumps(CHARACTERS[parts[1]]).encode())
        elif len(parts) == 3 and parts[2] == "card" and parts[1] == "amber":
            self.reply(404, b"no card")          # для Amber основної картинки немає
        elif len(parts) == 3 and parts[2] in ("card", "icon-big") and parts[1] in CHARACTERS:
            self.reply(200, PNG, "image/png")
        else:
            self.reply(404, b"{}")


class ParseTest(unittest.TestCase):
    def test_full_character(self):
        entry = parse_character("amber", CHARACTERS["amber"], "http://x/amber/card")
        self.assertEqual((entry.name, entry.vision, entry.weapon, entry.rarity),
                         ("Amber", "Pyro", "Bow", 4))
        self.assertEqual(entry.image_url, "http://x/amber/card")
        self.assertEqual(entry.short_info(), "Pyro · Bow · 4★")

    def test_missing_fields_get_defaults(self):
        entry = parse_character("x", {"name": "X"})
        self.assertEqual((entry.title, entry.vision, entry.rarity), ("-", "-", 4))

    def test_list_response_takes_first(self):
        self.assertEqual(parse_character("traveler", [{"name": "Aether"}]).name, "Aether")

    def test_bad_data(self):
        for bad in ({}, {"name": " "}, [], "text", None):
            with self.assertRaises(ValueError):
                parse_character("x", bad)

    def test_wrong_rarity_is_replaced(self):
        self.assertEqual(parse_character("x", {"name": "X", "rarity": "five"}).rarity, 4)
        self.assertEqual(parse_character("x", {"name": "X", "rarity": 9}).rarity, 4)

    def test_dict_roundtrip(self):
        entry = parse_character("amber", CHARACTERS["amber"], "u")
        self.assertEqual(CatalogEntry.from_dict(entry.to_dict()), entry)


class ProfileFromEntryTest(unittest.TestCase):
    def test_stats_depend_on_rarity_and_weapon(self):
        five = profile_from_entry(parse_character("a", CHARACTERS["albedo"]))
        four = profile_from_entry(parse_character("b", CHARACTERS["amber"]))
        self.assertGreater(five.health, four.health)
        self.assertGreater(five.damage, four.damage)
        self.assertGreater(four.speed, five.speed)   # лук швидший за меч

    def test_has_element_ability(self):
        profile = profile_from_entry(parse_character("a", CHARACTERS["albedo"]))
        self.assertEqual(profile.abilities[0].kind, "magic")
        self.assertIn("Geo", profile.abilities[0].name)

    def test_unknown_element_has_no_ability(self):
        profile = profile_from_entry(parse_character("x", {"name": "X"}))
        self.assertEqual(profile.abilities, [])


class RepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeServer)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.repo = JsonCatalogRepository(self.folder, GenshinApi(self.url, timeout=5))
        FakeServer.hits.clear()

    def test_empty_before_first_refresh(self):
        self.assertEqual(self.repo.entries(), [])

    def test_refresh_skips_broken_and_sorts(self):
        found = self.repo.refresh()
        self.assertEqual([e.name for e in found], ["Albedo", "Amber"])  # broken пропущено
        self.assertEqual(found[0].image_url, f"{self.url}/characters/albedo/card")

    def test_entries_come_from_cache_without_network(self):
        self.repo.refresh()
        FakeServer.hits.clear()
        self.assertEqual(len(self.repo.entries()), 2)
        self.assertEqual(FakeServer.hits, [])

    def test_refresh_progress(self):
        calls = []
        self.repo.refresh(lambda done, total: calls.append((done, total)))
        self.assertEqual(calls[-1], (3, 3))

    def test_failed_character_keeps_old_entry(self):
        self.repo.refresh()
        CHARACTERS["amber"], saved = {"nonsense": 1}, CHARACTERS["amber"]
        try:
            found = self.repo.refresh()
        finally:
            CHARACTERS["amber"] = saved
        self.assertIn("Amber", [e.name for e in found])

    def test_portrait_downloaded_once(self):
        albedo = self.repo.refresh()[0]
        self.assertIsNone(self.repo.cached_portrait(albedo))

        path = self.repo.fetch_portrait(albedo)
        self.assertEqual(path.read_bytes(), PNG)
        self.assertEqual(path.suffix, ".png")
        self.assertEqual(self.repo.cached_portrait(albedo), path)

        FakeServer.hits.clear()
        self.assertEqual(self.repo.fetch_portrait(albedo), path)
        self.assertEqual(FakeServer.hits, [])          # другий раз із диска

    def test_portrait_falls_back_to_other_image_type(self):
        amber = [e for e in self.repo.refresh() if e.id == "amber"][0]
        path = self.repo.fetch_portrait(amber)          # card -> 404, icon-big -> ок
        self.assertEqual(path.read_bytes(), PNG)

    def test_not_an_image(self):
        entry = CatalogEntry(id="albedo", name="Albedo", image_url=f"{self.url}/characters/albedo")
        with self.assertRaises(StorageError):
            self.repo.fetch_portrait(entry)             # сервер віддає JSON
        self.assertIsNone(self.repo.cached_portrait(entry))

    def test_server_down(self):
        repo = JsonCatalogRepository(self.folder, GenshinApi("http://127.0.0.1:1", timeout=2))
        with self.assertRaises(StorageError):
            repo.refresh()

    def test_corrupted_cache(self):
        self.folder.joinpath("catalog.json").write_text("{ not json", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.repo.entries()


if __name__ == "__main__":
    unittest.main()
