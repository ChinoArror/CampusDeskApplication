from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin

import requests

#
#
CALENDAR_PAGE_URL = "https://dean.xjtu.edu.cn/xxfw/xl.htm"

#
_HREF_ATTRIBUTE = re.compile(r"""href=["']([^"']+)["']""", re.I)
_TITLE_ATTRIBUTE = re.compile(r"""title=["']([^"']*)["']""", re.I)
_ANCHOR = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S | re.I)
_IMAGE_URL = re.compile(r"\.(?:jpe?g|png)(?:\?|$)", re.I)
_YEAR = re.compile(r"(\d{4})-(\d{4})")


@dataclass(frozen=True)
class CalendarImage:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    year: str | None  #
    url: str  #

    @property
    def label(self) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return f"{self.year} \u5b66\u5e74" if self.year else '\u672a\u6807\u6ce8\u5b66\u5e74'


class SchoolCalendar:
    PAGE_URL = CALENDAR_PAGE_URL

    def __init__(self, session: requests.Session):
        self.session = session

    def get_calendar_images(self) -> list[CalendarImage]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.get(self.PAGE_URL, timeout=20)
        response.raise_for_status()
        return self.parse_calendar_images(response.text, self.PAGE_URL)

    @staticmethod
    def parse_calendar_images(html: str, page_url: str = CALENDAR_PAGE_URL) -> list[CalendarImage]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        images: list[CalendarImage] = []
        seen: set[str] = set()
        for attributes, inner in _ANCHOR.findall(html):
            href = _HREF_ATTRIBUTE.search(attributes)
            #
            if href is None or "<img" not in inner.lower():
                continue
            url = _https_url(urljoin(page_url, href.group(1)))
            if url in seen or not _IMAGE_URL.search(url):
                continue
            seen.add(url)
            title = _TITLE_ATTRIBUTE.search(attributes)
            images.append(CalendarImage(_extract_year(title.group(1) if title else "", url), url))
        return _infer_years(images)


def _extract_year(title: str, url: str) -> str | None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    file_name = url.split("?", 1)[0].rsplit("/", 1)[-1]
    match = _YEAR.search(title) or _YEAR.search(file_name)
    return f"{match.group(1)}-{match.group(2)}" if match else None


def _shift_year(year: str, delta: int) -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    start, end = year.split("-")
    return f"{int(start) + delta}-{int(end) + delta}"


def _infer_years(images: list[CalendarImage]) -> list[CalendarImage]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    resolved: list[str | None] = [image.year for image in images]

    expected = None
    for index, year in enumerate(resolved):
        if year is None:
            resolved[index] = expected
        expected = _shift_year(resolved[index], -1) if resolved[index] else None

    first_known = next((index for index, year in enumerate(resolved) if year), None)
    if first_known:
        for index in range(first_known - 1, -1, -1):
            resolved[index] = _shift_year(resolved[index + 1], 1)

    return [CalendarImage(year, image.url) for image, year in zip(images, resolved)]


def _https_url(url: str) -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return "https://" + url[len("http://"):] if url.startswith("http://") else url
