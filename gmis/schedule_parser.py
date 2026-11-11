#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"Legacy implementation reference. See SOURCE_GUIDE.md."

import re
from typing import List, Dict, Optional
from lxml import html


def parse_html_to_json(html_content: str) -> list:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    courses = []

    #
    js_course_data = _extract_js_course_data(html_content)

    for course_data in js_course_data:
        course_info = _parse_course_to_dict(course_data)
        if course_info and course_info not in courses:
            courses.append(course_info)

    return courses

def _extract_js_course_data(html_content: str) -> List[Dict]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    course_data_list = []

    #
    #
    pattern = r'document\.getElementById\("td_(\d+)_(\d+)"\);\s*if\s*\(td\.innerHTML!=""\)\s*td\.innerHTML\+="<br><br>";\s*td\.innerHTML\+="([^"]+)";'

    matches = re.findall(pattern, html_content, re.MULTILINE | re.DOTALL)

    for match in matches:
        day_of_week = int(match[0])  #
        period = int(match[1])  #
        course_text = match[2]  #

        course_data_list.append({
            'day_of_week': day_of_week,
            'period': period,
            'course_text': course_text
        })

    return course_data_list

def _parse_course_to_dict(course_data: Dict) -> Optional[Dict]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    try:
        course_text = course_data['course_text']
        day_of_week = course_data['day_of_week']

        #

        #
        name_match = re.search('\u8bfe\u7a0b\uff1a([^<]+)', course_text)
        class_match = re.search('\u73ed\u7ea7\uff1a([^<]+)', course_text)
        teacher_match = re.search('\u6559\u5e08\uff1a([^<]+)', course_text)
        classroom_match = re.search('\u6559\u5ba4\uff1a([^<]+)', course_text)
        periods_match = re.search('\u8282\u6b21\uff1a([^<]+)', course_text)
        weeks_match = re.search('\u5468\u6b21\uff1a([^<]+)', course_text)

        if not all([name_match, class_match, teacher_match, classroom_match, periods_match, weeks_match]):
            print(f"Warning: \u65e0\u6cd5\u5b8c\u6574\u89e3\u6790\u8bfe\u7a0b\u4fe1\u606f: {course_text}")
            return None

        name = name_match.group(1).strip()
        # class_name = class_match.group(1).strip()
        teacher = teacher_match.group(1).strip()
        classroom = classroom_match.group(1).strip()
        periods = periods_match.group(1).strip()
        weeks = weeks_match.group(1).strip()

        #
        period_start, period_end = _parse_periods(periods)
        return {
            'name': name,
            'teacher': teacher,
            'classroom': classroom,
            'periods': periods,
            'weeks': weeks,
            'day_of_week': day_of_week,
            'period_start': period_start,
            'period_end': period_end
        }

    except Exception as e:
        print(f"Error: \u89e3\u6790\u8bfe\u7a0b\u6570\u636e\u65f6\u51fa\u9519: {e}")
        return None

def _parse_periods(periods_str: str) -> tuple:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    try:
        if '-' in periods_str:
            start, end = periods_str.split('-')
            return int(start.strip()), int(end.strip())
        else:
            #
            period = int(periods_str.strip())
            return period, period
    except Exception:
        return 0, 0

def parse_semester_options(html_content: str) -> Dict[str, str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    semester_mapping = {}

    #
    tree = html.fromstring(html_content)

    #
    options = tree.xpath('//select[@id="drpxq"]/option')

    for option in options:
        value = option.get('value')
        name = option.text
        if value and name:
            semester_mapping[name.strip()] = value.strip()

    return semester_mapping


def parse_current_semester(html_content: str) -> Optional[str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    tree = html.fromstring(html_content)
    current_option = tree.xpath('//select[@id="drpxq"]/option[@selected="selected"]')
    if current_option:
        return current_option[0].text
    return None
