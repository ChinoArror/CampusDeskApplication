from typing import Iterable, Union

from .filter import NAME_CLASS, Filter


class Ruleset:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, filters: Union[Iterable[Filter], Filter] = None, name=None, enable=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if isinstance(filters, Filter):
            filters = [filters]
        self.filters = list(filters) if filters else []
        self.name = name
        #
        self.enable = enable

    def add_filter(self, filter_: Filter):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.filters.append(filter_)

    def remove_filter(self, filter_: Filter):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.filters.remove(filter_)

    def clear(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.filters.clear()

    def add_filters(self, filter_: Iterable[Filter]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.filters.extend(filter_)

    def remove_filters(self, filter_: Iterable[Filter]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for f in filter_:
            self.filters.remove(f)

    def stringify(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return '\u4e14'.join([one.stringify() for one in self.filters])

    def __call__(self, notification) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for filter_ in self.filters:
            if not filter_(notification):
                return False
        return True

    def __repr__(self):
        return f"Ruleset(filters={self.filters})"

    def dump(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return {"name": self.name, "filters": [filter_.dump() for filter_ in self.filters], "enable": self.enable}

    @classmethod
    def load(cls, data):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        filters = []
        for filter_data in data["filters"]:
            filters.append(NAME_CLASS[filter_data['class']].load(filter_data))
        return cls(filters, data["name"], data["enable"])
