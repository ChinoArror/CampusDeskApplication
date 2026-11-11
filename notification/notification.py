import datetime
from typing import Iterable

from .source import migrate_notification_source, normalize_source_id


class Notification:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, title, link, source: str, description="", tags: Iterable[str] = None, date: datetime.date = None, is_read=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.title = title
        self.link = link
        self.source = normalize_source_id(source)
        self.description = description
        #
        self.tags = set(tags) if tags else set()

        if date is None:
            date = datetime.date.today()

        self.date = date
        #
        self.is_read = is_read

    def __eq__(self, other):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not isinstance(other, Notification):
            return NotImplemented
        return self.title == other.title and self.link == other.link and self.source == other.source

    def __repr__(self):
        return f"Notification(title={self.title}, link={self.link}, source={self.source}, date={self.date})"

    def __str__(self):
        return f"Notification: {self.title} ({self.source})"

    def dump(self):
        return {
            "title": self.title,
            "link": self.link,
            "source": self.source,
            "description": self.description,
            "tags": list(self.tags),
            "date": self.date.isoformat(),
            "is_read": self.is_read
        }

    @classmethod
    def load(cls, data):
        return cls(
            title=data["title"],
            link=data["link"],
            source=migrate_notification_source(data["source"]),
            description=data.get("description", ""),
            tags=data.get("tags", []),
            date=datetime.date.fromisoformat(data["date"]),
            is_read=data.get("is_read", False)
        )
