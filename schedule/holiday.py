#
#
import datetime

import requests


def get_holidays(session=None):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if session is None:
        response = requests.get("https://www.shuyz.com/githubfiles/china-holiday-calender/master/holidayAPI.json")
    else:
        response = session.get("https://www.shuyz.com/githubfiles/china-holiday-calender/master/holidayAPI.json")
    return response.json()


def get_holidays_nate(session=None, year=None):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if year is None:
        year = datetime.date.today().year

    if session is None:
        response = requests.get(f"https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json")
    else:
        response = session.get(f"https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json")
    return response.json()


def get_holiday_days(session=None) -> list[datetime.date]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    try:
        holidays = get_holidays(session)
    except requests.exceptions.RequestException:
        year = datetime.date.today().year
        holidays_now = get_holidays_nate(session, year)
        #
        try:
            holidays_next = get_holidays_nate(session, year + 1)
        except requests.exceptions.RequestException:
            holidays_next = {"days": {}}
        holiday_days = []
        for one in holidays_now["days"]:
            if one['isOffDay']:
                holiday_days.append(datetime.datetime.strptime(one['date'], "%Y-%m-%d").date())
        for one in holidays_next["days"]:
            if one['isOffDay']:
                holiday_days.append(datetime.datetime.strptime(one['date'], "%Y-%m-%d").date())
    else:
        holiday_days = []
        for year in holidays["Years"]:
            for holiday in holidays["Years"][year]:
                start_date = datetime.datetime.strptime(holiday["StartDate"], "%Y-%m-%d").date()
                end_date = datetime.datetime.strptime(holiday["EndDate"], "%Y-%m-%d").date()
                holiday_days.extend([start_date + datetime.timedelta(days=i) for i in range((end_date - start_date).days + 1)])
    return holiday_days
