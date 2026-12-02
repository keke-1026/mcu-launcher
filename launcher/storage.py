import json
import os

DIR = "/data"
MAX_BYTES = 32768


def _ensure_dir():
    try:
        os.mkdir(DIR)
    except OSError:
        pass


def _clone(val):
    if isinstance(val, (list, dict)):
        return json.loads(json.dumps(val))
    return val


class Storage:
    def __init__(self, app_name):
        self._path = DIR + "/" + app_name + ".json"
        self._data = None
        self._last_json = None

    def _read(self):
        if self._data is None:
            try:
                with open(self._path) as f:
                    text = f.read()
                self._data = json.loads(text)
                self._last_json = json.dumps(self._data)
            except (OSError, ValueError):
                self._data = {}
                self._last_json = "{}"
        return self._data

    def load(self, key, default=None):
        data = self._read()
        if key not in data:
            return default
        return _clone(data[key])

    def save(self, key, value):
        data = self._read()
        new = dict(data)
        new[key] = _clone(value)
        text = json.dumps(new)
        if text == self._last_json:
            return
        if len(text) > MAX_BYTES:
            raise ValueError("storage limit")
        _ensure_dir()
        tmp = self._path + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.rename(tmp, self._path)
        self._data = new
        self._last_json = text