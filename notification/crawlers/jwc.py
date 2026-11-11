#
#
import datetime
import urllib.parse
from typing import List

from lxml import etree

from notification.crawlers.crawler import Crawler, pass_challenge_for_website
from ..notification import Notification
from ..source import Source


class JWC(Crawler):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, pages=1):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(pages)
        self.source = Source.JWC
        self.url = "https://dean.xjtu.edu.cn/jxxx/jxtz2.htm"

    def get_notifications(self, clear_repeat=True) -> List[Notification]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        url = self.url
        notifications = []
        session = pass_challenge_for_website(url, "https://dean.xjtu.edu.cn/dynamic_challenge")

        for i in range(self.pages):
            response = session.get(url)

            response.raise_for_status()
            #
            html = response.content.decode("utf-8")

            #
            html_parser = etree.HTML(html, base_url=self.url)
            list_ = html_parser.xpath('//*[@id="ny-main"]/div[3]/ul')
            for li in list_[0].xpath('./li'):
                title = li.xpath('./a/text()')[0]
                link = li.xpath('./a/@href')[0]
                link = urllib.parse.urljoin(response.url, link)
                try:
                    date = li.xpath('./span/text()')[0]
                    date = datetime.date.fromisoformat(date)
                except ValueError:
                    date = datetime.date.today()
                tag = li.xpath('./a/i/text()')[0].strip("[]")
                notifications.append(Notification(title, link, self.source, date=date, tags=(tag,)))
            next_url_segment = html_parser.xpath('//*[@id="ny-main"]/div[3]/div/span/span[last()-1]/a/@href')[0]
            url = urllib.parse.urljoin(response.url, next_url_segment)

        if clear_repeat:
            no = []
            for notification in notifications:
                if notification not in no:
                    no.append(notification)
            notifications = no

        return notifications







