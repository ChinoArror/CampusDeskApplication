from abc import ABC, abstractmethod

from .notification import Notification


class Filter(ABC):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    @abstractmethod
    def __call__(self, notification: Notification) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    @abstractmethod
    def dump(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    @classmethod
    @abstractmethod
    def load(cls, config: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    @abstractmethod
    def stringify(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."


class TitleIncludeFilter(Filter):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, title: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.title = title

    def __call__(self, notification: Notification) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.title in notification.title

    def __repr__(self):
        return f"TitleIncludeFilter(title={self.title})"

    def dump(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return {
            "class": CLASS_NAME[type(self)],
            "title": self.title
        }

    @classmethod
    def load(cls, config: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(config["title"])

    def stringify(self):
        return f"\u6807\u9898\u5305\u542b {self.title} "


class TitleExcludeFilter(Filter):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, title: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.title = title

    def __call__(self, notification: Notification) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.title not in notification.title

    def __repr__(self):
        return f"TitleExcludeFilter(title={self.title})"

    def dump(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return {
            "class": CLASS_NAME[type(self)],
            "title": self.title
        }

    @classmethod
    def load(cls, config: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(config["title"])

    def stringify(self):
        return f"\u6807\u9898\u4e0d\u5305\u542b {self.title} "


class TagIncludeFilter(Filter):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, tag: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.tag = tag

    def __call__(self, notification: Notification) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.tag in notification.tags

    def __repr__(self):
        return f"TagIncludeFilter(tag={self.tag})"

    def dump(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return {
            "class": CLASS_NAME[type(self)],
            "tag": self.tag
        }

    @classmethod
    def load(cls, config: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(config["tag"])

    def stringify(self):
        return f"\u6807\u7b7e\u5305\u542b {self.tag} "


class TagExcludeFilter(Filter):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, tag: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.tag = tag

    def __call__(self, notification: Notification) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.tag not in notification.tags

    def __repr__(self):
        return f"TagExcludeFilter(tag={self.tag})"

    def dump(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return {
            "class": CLASS_NAME[type(self)],
            "tag": self.tag
        }

    @classmethod
    def load(cls, config: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(config["tag"])

    def stringify(self):
        return f"\u6807\u7b7e\u4e0d\u5305\u542b {self.tag} "


#
CLASS_NAME = {
    Filter: "Filter",
    TitleIncludeFilter: "TitleIncludeFilter",
    TitleExcludeFilter: "TitleExcludeFilter",
    TagIncludeFilter: "TagIncludeFilter",
    TagExcludeFilter: "TagExcludeFilter",
}

#
NAME_CLASS = {
    "Filter": Filter,
    "TitleIncludeFilter": TitleIncludeFilter,
    "TitleExcludeFilter": TitleExcludeFilter,
    "TagIncludeFilter": TagIncludeFilter,
    "TagExcludeFilter": TagExcludeFilter,
}
