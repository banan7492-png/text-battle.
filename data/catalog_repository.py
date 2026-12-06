"""Кеш каталогу на диску: catalog.json і папка portraits/ з картинками."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from core.catalog import CatalogEntry, parse_character
from core.errors import StorageError
from core.repository import CatalogRepository
from .files import read_json, write_json
from .genshin_api import IMAGE_KINDS, ApiError

WORKERS = 8  # стільки запитів одночасно (80 персонажів по одному йшли б дуже довго)


def image_extension(data):
    """Тип картинки за першими байтами. None, якщо це не картинка."""
    if data.startswith(b"\x89PNG"):
        return ".png"
    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"GIF8"):
        return ".gif"
    return None


class JsonCatalogRepository(CatalogRepository):
    def __init__(self, folder, api):
        self.folder = Path(folder)
        self.api = api
        self.catalog_file = self.folder / "catalog.json"
        self.portraits = self.folder / "portraits"

    # ---------------------------------------------------------------- дані

    def entries(self) -> List[CatalogEntry]:
        try:
            raw = read_json(self.catalog_file)
        except FileNotFoundError:
            return []
        try:
            return [CatalogEntry.from_dict(item) for item in raw["characters"]]
        except (KeyError, TypeError, ValueError) as e:
            raise StorageError(f"Файл {self.catalog_file} має неправильний формат: {e}")

    def refresh(self, progress=None) -> List[CatalogEntry]:
        ids = self.api.list_ids()  # якщо навіть списку немає, далі нема що робити
        old = {e.id: e for e in self.entries()}
        done = 0

        def load(char_id):
            try:
                data = self.api.get_character(char_id)
                return parse_character(char_id, data, self.api.image_url(char_id))
            except (StorageError, ValueError):
                return old.get(char_id)  # один збійний персонаж не псує весь каталог

        found = []
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for entry in pool.map(load, ids):
                done += 1
                if entry is not None:
                    found.append(entry)
                if progress:
                    progress(done, len(ids))

        if not found:
            raise StorageError("Не вдалося отримати жодного персонажа")
        found.sort(key=lambda e: e.name.casefold())
        write_json(self.catalog_file, {
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "characters": [e.to_dict() for e in found],
        })
        return found

    # ---------------------------------------------------------------- портрети

    def cached_portrait(self, entry) -> Optional[Path]:
        for path in self.portraits.glob(f"{entry.id}.*"):
            if path.suffix != ".tmp":
                return path
        return None

    def fetch_portrait(self, entry) -> Path:
        cached = self.cached_portrait(entry)
        if cached:
            return cached  # саме для цього кеш і потрібен: зайвих запитів немає

        data = self._download(entry)
        ext = image_extension(data)
        if ext is None:
            raise StorageError(f"Сервер повернув для {entry.name} не картинку")

        path = self.portraits / f"{entry.id}{ext}"
        tmp = path.with_suffix(ext + ".tmp")
        try:
            self.portraits.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
            tmp.replace(path)
        except OSError as e:
            raise StorageError(f"Не вдалося записати {path}: {e.strerror or e}")
        return path

    def _download(self, entry):
        """Пробує основне посилання, потім запасні типи зображень."""
        urls = [entry.image_url] if entry.image_url else []
        urls += [self.api.image_url(entry.id, kind) for kind in IMAGE_KINDS]
        last_error = None
        for url in dict.fromkeys(urls):  # без повторів, порядок зберігається
            try:
                return self.api.get_bytes(url)
            except ApiError as e:
                if e.status != 404:
                    raise  # проблема не в цьому типі картинки, інші теж не допоможуть
                last_error = e
        raise last_error or StorageError(f"Для {entry.name} немає портрета")
