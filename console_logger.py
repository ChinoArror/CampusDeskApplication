#
#


import os
import logging
from datetime import datetime
from typing import Literal

import colorama
import unicodedata
import re
from colorama import init
import platformdirs


LOG_PATH = platformdirs.user_log_dir("XJTUToolbox", ensure_exists=True)


class ColorCodeFilter(logging.Formatter):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    #
    color_pattern = re.compile(r'\033\[[0-9;]+m')

    def format(self, record):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        log_message = self._remove_color_codes(record.getMessage())
        record.msg = log_message
        #
        record.levelname = self._remove_color_codes(record.levelname)
        #
        return super().format(record)

    def _remove_color_codes(self, message):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.color_pattern.sub('', message)


#
init(autoreset=True)


class ColoredFormatter(logging.Formatter):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    #
    COLORS = {
        'DEBUG': '\033[94m',  #
        'INFO': '\033[92m',   #
        'WARNING': '\033[93m',  #
        'ERROR': '\033[91m',   #
        'CRITICAL': '\033[95m',  #
        'RESET': '\033[0m'   #
    }

    def format(self, record):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        log_level = record.levelname
        #
        color_start = self.COLORS.get(log_level, self.COLORS['RESET'])
        #
        color_end = self.COLORS['RESET']
        #
        record.levelname = f"{color_start}{log_level}{color_end}"
        #
        return super().format(record)


class Logger:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, level="INFO"):
        self._level = level
        self._init_logger()
        self._initialized = True

    def _init_logger(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._create_logger()
        self._create_logger_title()

    def _current_datetime(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return datetime.now().strftime("%Y-%m-%d")

    def _create_logger(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger = logging.getLogger('XJTUToolbox')
        self.logger.propagate = False
        self.logger.setLevel(self._level)

        #
        console_handler = logging.StreamHandler()
        console_formatter = ColoredFormatter('%(asctime)s | %(levelname)s | %(message)s')
        console_handler.setFormatter(console_formatter)
        self.logger.addHandler(console_handler)

        #
        file_handler = logging.FileHandler(os.path.join(LOG_PATH, f"{self._current_datetime()}.log"), encoding="utf-8")
        file_formatter = ColorCodeFilter('%(asctime)s | %(levelname)s | %(message)s')
        file_handler.setFormatter(file_formatter)
        self.logger.addHandler(file_handler)

    def _create_logger_title(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger_title = logging.getLogger('XJTUToolbox_title')
        self.logger_title.propagate = False
        self.logger_title.setLevel(self._level)

        #
        console_handler = logging.StreamHandler()
        console_formatter = logging.Formatter('%(message)s')
        console_handler.setFormatter(console_formatter)
        self.logger_title.addHandler(console_handler)

        #
        file_handler = logging.FileHandler(os.path.join(LOG_PATH, f"{self._current_datetime()}.log"), encoding="utf-8")
        file_formatter = logging.Formatter('%(message)s')
        file_handler.setFormatter(file_formatter)
        self.logger_title.addHandler(file_handler)

    def info(self, message):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.info(message)

    def debug(self, message):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.debug(message)

    def warning(self, message):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.warning(message)

    def error(self, message):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.error(message)

    def critical(self, message):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.critical(message)

    def hr(self, title, level: Literal[0, 1, 2] = 0, write=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            separator_length = 115
            title_lines = title.split('\n')
            separator = '+' + '-' * separator_length + '+'
            title_length = self._custom_len(title)
            half_separator_left = (separator_length - title_length) // 2
            half_separator_right = separator_length - title_length - half_separator_left

            if level == 0:
                formatted_title_lines = []

                for line in title_lines:
                    title_length_ = self._custom_len(line)
                    half_separator_left_ = (separator_length - title_length_) // 2
                    half_separator_right_ = separator_length - title_length_ - half_separator_left_

                    formatted_title_line = '|' + ' ' * half_separator_left_ + line + ' ' * half_separator_right_ + '|'
                    formatted_title_lines.append(formatted_title_line)

                formatted_title = f"{separator}\n" + "\n".join(formatted_title_lines) + f"\n{separator}"
            elif level == 1:
                formatted_title = '=' * half_separator_left + ' ' + title + ' ' + '=' * half_separator_right
            elif level == 2:
                formatted_title = '-' * half_separator_left + ' ' + title + ' ' + '-' * half_separator_right
            self._print_title(formatted_title, write)
        except Exception:
            pass

    def _custom_len(self, text):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in text)

    def _print_title(self, title, write):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if write:
            self.logger_title.info(title)
        else:
            print(title)


def black(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.BLACK}{text}{colorama.Fore.RESET}"


def grey(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.LIGHTBLACK_EX}{text}{colorama.Fore.RESET}"


def red(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.RED}{text}{colorama.Fore.RESET}"


def green(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.GREEN}{text}{colorama.Fore.RESET}"


def yellow(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.YELLOW}{text}{colorama.Fore.RESET}"


def blue(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.BLUE}{text}{colorama.Fore.RESET}"


def purple(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.MAGENTA}{text}{colorama.Fore.RESET}"


def cyan(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.CYAN}{text}{colorama.Fore.RESET}"


def white(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Fore.WHITE}{text}{colorama.Fore.RESET}"


def default(text):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return f"{colorama.Style.RESET_ALL}{text}"

