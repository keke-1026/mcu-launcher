# Per-app JSON storage.  Writes only when the value changed.
import json
import os

DIR = "/data"
MAX_BYTES = 4096   # provisional limit per app


def _ensure_dir():
    try:
        os.mkdir(DIR)
    except OSError:
        pass


class Storage:
    def __init__(self, app_name):
        self._path = DIR + "/" + app_name + ".json"
        self._data = None

    def _read(self):
        if self._data is None:
            try:
                with open(self._path) as f:
                    self._data = json.load(f)
            except (OSError, ValueError):
                self._data = {}
        return self._data

    def load(self, key, default=None):
        return self._read().get(key, default)

    def save(self, key, value):
        data = self._read()
        if key in data and data[key] == value:
            return                                   # unchanged: protect flash
        new = dict(data)
        new[key] = value
        text = json.dumps(new)
        if len(text) > MAX_BYTES:
            raise ValueError("storage limit")
        _ensure_dir()
        tmp = self._path + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.rename(tmp, self._path)                   # atomic-ish replace
        self._data = new
