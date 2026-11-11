#
import subprocess
import platform
from plyer import notification


def notify(title='', message='', app_name='', app_icon='',
               timeout=10, ticker='', toast=False, hints=None):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    try:
        notification.notify(
            title=title,
            message=message,
            app_name=app_name,
            app_icon=app_icon,
            timeout=timeout,
            ticker=ticker,
            toast=toast,
            hints=hints or {}
        )
    except AttributeError:
        # NoneType object has no attribute 'notify'
        #
        #
        #
        if platform.system() == "Darwin":
            #
            script = f'display notification "{message}" with title "{title}"'
            subprocess.run(["osascript", "-e", script])
