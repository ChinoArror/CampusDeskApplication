"""Capture the running offline workspace at two sizes in both themes.

Usage: python tools/capture_workspace.py [output_directory]

The script drives the real window with the fixture provider. It opens every
route, exercises a successful action, a rejected action, the multi-step
verification, and a failing list, and saves PNG files for review.
"""

import sys
from pathlib import Path

from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desktop_ui.appearance import ACCENT_PRESETS, Appearance  # noqa: E402
from desktop_ui.fixtures import FixtureTransport  # noqa: E402
from desktop_ui.gateway import PAGES, Gateway  # noqa: E402
from desktop_ui.i18n import Translator  # noqa: E402
from desktop_ui.window import Workspace  # noqa: E402


SIZES = {"desktop": (1280, 820), "compact": (760, 600)}
FAILING_OPERATION = "fitness.list"


class DemoTransport(FixtureTransport):
    """Fixture provider with one list that fails, to show the error state."""

    def __call__(self, request):
        if request["operation"] == FAILING_OPERATION:
            raise RuntimeError("simulated outage")
        return super().__call__(request)


def settle(window, extra=350):
    for _ in range(200):
        QTest.qWait(15)
        if not window.pending:
            QTest.qWait(extra)
            if not window.pending:
                return
    raise RuntimeError("A fixture request did not finish")


def save(widget, directory, name):
    QTest.qWait(120)
    if not widget.grab().save(str(directory / f"{name}.png")):
        raise RuntimeError(f"Cannot write {name}.png")


def action(page, action_id):
    return next(spec for spec in page.spec["actions"] if spec["id"] == action_id)


def select(page, row_id):
    page._reselect(row_id)
    QTest.qWait(30)
    return page.selected()


def open_page(window, key):
    window.show_route(key)
    settle(window)
    return window.pages.get(key)


def shoot_dialog(page, action_id, row, directory, name, choices=None, fill=None):
    dialog = page.build_dialog(action(page, action_id), row, choices=choices)
    for field, value in (fill or {}).items():
        dialog.fields[field].input.setText(value)
    dialog.show()
    QTest.qWait(250)
    save(dialog, directory, name)
    dialog.close()
    dialog.deleteLater()


def capture_run(label, size, appearance, directory, tr, full):
    window = Workspace(Gateway(DemoTransport()), tr, appearance)
    window.resize(*size)
    window.show()
    settle(window)
    prefix = f"{label}-"
    save(window, directory, prefix + "home")

    if full:
        for key in PAGES:
            page = open_page(window, key)
            if key != FAILING_OPERATION.split(".")[0] and not page.rows:
                raise RuntimeError(f"Expected fictional rows in {key}")

    catalog = open_page(window, "catalog")
    row = select(catalog, "sec-3")
    save(window, directory, prefix + "catalog")
    shoot_dialog(catalog, "registration.submit", row, directory, prefix + "dialog-submit")
    shoot_dialog(catalog, "plans.add_section", row, directory, prefix + "dialog-plan",
                 choices={"plan_id": [("plan-1", "Next term (plan-1)")]})
    catalog.filters_button.setChecked(True)
    catalog.set_filters(open_only=True)
    settle(window)
    save(window, directory, prefix + "catalog-filtered")
    catalog.search.setText("no such course")
    catalog.refresh()
    settle(window)
    save(window, directory, prefix + "catalog-empty")
    catalog.reset_filters()
    catalog.filters_button.setChecked(False)
    settle(window)

    # Rejected action: the full, conflicting section.
    rejected = select(catalog, "sec-2")
    catalog.send_action(action(catalog, "registration.submit"), {"section_id": rejected["id"]}, rejected,
                        "Submit enrollment")
    settle(window)
    save(window, directory, prefix + "catalog-rejected")
    # Accepted action: shown as accepted first, then checked separately.
    accepted = select(catalog, "sec-3")
    catalog.send_action(action(catalog, "registration.submit"), {"section_id": accepted["id"]}, accepted,
                        "Submit enrollment")
    QTest.qWait(250)
    save(window, directory, prefix + "catalog-accepted")
    settle(window, 1100)
    save(window, directory, prefix + "catalog-completed")

    queue = open_page(window, "queue")
    row = select(queue, "queue-1")
    save(window, directory, prefix + "queue")
    shoot_dialog(queue, "queue.configure", row, directory, prefix + "dialog-schedule")

    for key in ("enrolled", "watchlist", "plans", "activity"):
        page = open_page(window, key)
        page.table.selectRow(0)
        save(window, directory, prefix + key)
    enrolled = window.pages["enrolled"]
    window.show_route("enrolled")
    settle(window)
    enrolled.table.selectRow(0)
    shoot_dialog(enrolled, "registration.withdraw", enrolled.selected(), directory, prefix + "dialog-withdraw")

    weekly = open_page(window, "weekly")
    if not weekly.narrow:
        weekly.grid.select_index(1)
    else:
        weekly.table.selectRow(1)
    save(window, directory, prefix + "weekly")
    preview = open_page(window, "preview")
    preview.set_filters(plan_id="plan-1")
    settle(window)
    save(window, directory, prefix + "preview")

    accounts = open_page(window, "accounts")
    row = select(accounts, "acct-1")
    accounts.send_action(action(accounts, "session.sign_in"),
                         {"account_id": "acct-1", "login": "demo", "secret": "example"}, row, "Sign in")
    settle(window)
    select(accounts, "acct-1")
    save(window, directory, prefix + "accounts-verification")
    shoot_dialog(accounts, "session.send_code", accounts.selected(), directory, prefix + "dialog-send-code")
    challenge = accounts.challenge["acct-1"]["challenge_id"]
    accounts.send_action(action(accounts, "session.send_code"),
                         {"account_id": "acct-1", "challenge_id": challenge, "image_answer": "DESK"},
                         accounts.selected(), "Send verification code")
    settle(window)
    select(accounts, "acct-1")
    shoot_dialog(accounts, "session.verify", accounts.selected(), directory, prefix + "dialog-verify")
    accounts.send_action(action(accounts, "session.verify"),
                         {"account_id": "acct-1", "challenge_id": challenge, "code": "123456"},
                         accounts.selected(), "Verify code")
    settle(window)
    select(accounts, "acct-1")
    save(window, directory, prefix + "accounts")

    for key in ("learning", "rooms", "notices", "library"):
        page = open_page(window, key)
        page.table.selectRow(0)
        save(window, directory, prefix + key)
    open_page(window, "fitness")
    save(window, directory, prefix + "error-state")
    window.show_route("settings")
    settle(window)
    save(window, directory, prefix + "settings")
    window.close()
    window.deleteLater()


def main():
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "screenshots"
    directory.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    tr = Translator.from_file("en", ROOT / "locale.en.json")
    for mode in ("light", "dark"):
        for name, size in SIZES.items():
            capture_run(f"{mode}-{name}", size, Appearance(mode=mode), directory, tr, full=mode == "light")
    # One restyled variant shows that the appearance settings reach every surface.
    capture_run("custom-desktop", SIZES["desktop"],
                Appearance(accent=ACCENT_PRESETS["Indigo"], corners="round", density="spacious", text_size=14,
                           nav_labels=False), directory, tr, full=False)
    print(f"Opened {len(PAGES) + 2} routes; saved {len(list(directory.glob('*.png')))} screenshots to {directory}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
