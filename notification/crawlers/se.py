#
#
import datetime
import urllib.parse
from typing import List

from lxml import etree

from notification.crawlers.crawler import Crawler, pass_challenge_for_website
from ..notification import Notification
from ..source import Source


class SE(Crawler):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, pages=1):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(pages)
        self.source = Source.SE
        self.url = "https://se.xjtu.edu.cn/xwgg/tzgg.htm"

    def get_notifications(self, clear_repeat=True) -> List[Notification]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        notifications = []
        url = self.url
        session = pass_challenge_for_website(url, challenge_url="https://se.xjtu.edu.cn/dynamic_challenge")

        for i in range(self.pages):
            response = session.get(url)
            response.raise_for_status()
            html = response.content.decode("utf-8")

            #
            html_parser = etree.HTML(html, base_url=self.url)
            list_ = html_parser.xpath('/html/body/main/div/div[2]/div[2]/ul')
            for li in list_[0].xpath('./li'):
                title = li.xpath('./a/p[2]/text()')[0]
                link = li.xpath('./a/@href')[0]
                link = urllib.parse.urljoin(response.url, link)
                date = li.xpath('./a/p[1]/span/text()')[0]
                date = datetime.date.fromisoformat(date)
                notifications.append(Notification(title, link, self.source, date=date))
            #
            next_url_segment = html_parser.xpath('/html/body/main/div/div[2]/div[2]/div/div/span[2]/span[last()-1]/a/@href')[0]
            url = urllib.parse.urljoin(response.url, next_url_segment)

        if clear_repeat:
            no = []
            for notification in notifications:
                if notification not in no:
                    no.append(notification)
            notifications = no

        return notifications







