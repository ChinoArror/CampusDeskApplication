"""Locale keys are stable independently of page labels and operation names."""

from pathlib import Path
import json


class Translator:
    def __init__(self, locale="en", messages=None):
        self.locale = locale
        self.messages = dict(messages or {})

    @classmethod
    def from_file(cls, locale, path):
        return cls(locale, json.loads(Path(path).read_text(encoding="utf-8")))

    def __call__(self, key, english, **params):
        message = self.messages.get(key, english)
        try:
            return message.format(**params)
        except (KeyError, ValueError):
            try:
                return english.format(**params)
            except (KeyError, ValueError):
                return english
