"""Запити до https://genshin.jmp.blue. Тут лише мережа, розбір відповідей робить core."""
import json
import os
import urllib.error
import urllib.request

from core.errors import StorageError

BASE_URL = "https://genshin.jmp.blue"
# Типи зображень на сервері. Беремо перший, що є; решта на випадок, якщо його немає.
IMAGE_KINDS = ["card", "icon-big", "icon"]


class ApiError(StorageError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status  # HTTP-код, None, якщо відповіді не було взагалі


class GenshinApi:
    def __init__(self, base_url=None, timeout=15):
        # TEXTBATTLE_API дозволяє підставити інший сервер (для перевірок без інтернету)
        base_url = base_url or os.environ.get("TEXTBATTLE_API") or BASE_URL
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def character_url(self, char_id):
        return f"{self.base_url}/characters/{char_id}"

    def image_url(self, char_id, kind=IMAGE_KINDS[0]):
        return f"{self.character_url(char_id)}/{kind}"

    def get_bytes(self, url):
        request = urllib.request.Request(url, headers={"User-Agent": "TextBattle/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            e.close()
            raise ApiError(f"Сервер відповів {e.code} на {url}", status=e.code)
        except (urllib.error.URLError, OSError) as e:  # у т.ч. таймаут
            raise ApiError(f"Немає зв'язку із сервером ({url}): {getattr(e, 'reason', e)}")

    def get_json(self, url):
        raw = self.get_bytes(url)
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError as e:
            raise ApiError(f"Сервер повернув не JSON ({url}): {e}")

    def list_ids(self):
        """Ідентифікатори всіх персонажів, наприклад ['albedo', 'amber', ...]."""
        data = self.get_json(f"{self.base_url}/characters")
        if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
            raise ApiError("Список персонажів має неочікуваний формат")
        return data

    def get_character(self, char_id):
        return self.get_json(self.character_url(char_id))
