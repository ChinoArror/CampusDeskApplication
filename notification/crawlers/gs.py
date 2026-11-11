#
#
import urllib.parse
import datetime

from lxml import etree
import requests

from notification.crawlers.crawler import Crawler
from ..notification import Notification
from ..source import Source


class GS(Crawler):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, pages=1):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(pages)
        self.source = Source.GS
        self.url = "https://gs.xjtu.edu.cn/zh-hans/xsgz/tzgg"

    def get_notifications(self, clear_repeat=True) -> list[Notification]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        notifications = []
        notifications.extend(self.one_part("https://gs.xjtu.edu.cn/tzgg/zsgz.htm", '\u62db\u751f\u5de5\u4f5c'))
        notifications.extend(self.one_part("https://gs.xjtu.edu.cn/tzgg/pygz.htm", '\u57f9\u517b\u5de5\u4f5c'))
        notifications.extend(self.one_part("https://gs.xjtu.edu.cn/tzgg/gjjl.htm", '\u56fd\u9645\u4ea4\u6d41'))
        notifications.extend(self.one_part("https://gs.xjtu.edu.cn/tzgg/xwgz.htm", '\u5b66\u4f4d\u5de5\u4f5c'))
        notifications.extend(self.one_part("https://gs.xjtu.edu.cn/tzgg/yggz.htm", '\u7814\u5de5\u5de5\u4f5c'))
        notifications.extend(self.one_part("https://gs.xjtu.edu.cn/tzgg/zhgz.htm", '\u7efc\u5408\u5de5\u4f5c'))

        if clear_repeat:
            no = []
            for notification in notifications:
                if notification not in no:
                    no.append(notification)
            notifications = no

        return notifications

    def one_part(self, url, tag_name):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        notifications = []
        for i in range(self.pages):
            response = requests.get(url)
            response.raise_for_status()

            html = response.content.decode("utf-8")
            html_parser = etree.HTML(html)
            #
            list_ = html_parser.xpath('//*[@id="wrapper"]/div[4]/div/div[2]/div[2]/ul')
            for li in list_[0].xpath('./li'):
                title = li.xpath('./a/text()')[0]
                link = li.xpath('./a/@href')[0]
                link = urllib.parse.urljoin(response.url, link)
                try:
                    date = li.xpath('./span/text()')[0]
                    date = datetime.date.fromisoformat(date)
                except ValueError:
                    date = datetime.date.today()
                notifications.append(Notification(title, link, self.source, date=date, tags=(tag_name,)))
            #
            #
            if i == 0:
                a = 1
            else:
                a = 3
            try:
                url_segment = html_parser.xpath(f'//*[@id="wrapper"]/div[4]/div/div[2]/div[2]/div/table/tr[1]/td[1]/table/tr[1]/td[2]/div/a[{a}]/@href')[0]
            except IndexError:
                #
                break
            url = urllib.parse.urljoin(response.url, url_segment)

        return notifications







