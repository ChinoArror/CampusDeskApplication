"""Small, optional animations built on Qt's animation framework.

Every helper applies the end state immediately when motion is disabled, so
behavior never depends on an animation finishing.
"""

from PyQt5.QtCore import QAbstractAnimation, QEasingCurve, QPropertyAnimation, Qt, QVariantAnimation
from PyQt5.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget


class Motion:
    enabled = True
    FAST = 140
    BASE = 200
    SLOW = 280


def animate_value(owner, start, end, on_value, duration: int = Motion.BASE,
                  easing=QEasingCurve.OutCubic, on_finished=None):
    """Animate between two values, or jump to the end when motion is off."""
    if not Motion.enabled or duration <= 0:
        on_value(end)
        if on_finished:
            on_finished()
        return None
    animation = QVariantAnimation(owner)
    animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setDuration(duration)
    animation.setEasingCurve(easing)
    animation.valueChanged.connect(on_value)
    if on_finished:
        animation.finished.connect(on_finished)
    animation.start(QAbstractAnimation.DeleteWhenStopped)
    return animation


def crossfade(widget: QWidget, change, duration: int = Motion.BASE) -> None:
    """Run `change`, fading from a snapshot of the old content to the new content.

    Only the snapshot label carries an opacity effect, so live widgets are
    never rendered through an effect.
    """
    if not Motion.enabled or not widget.isVisible() or widget.width() < 2:
        change()
        return
    snapshot = widget.grab()
    change()
    overlay = QLabel(widget)
    overlay.setPixmap(snapshot)
    overlay.setGeometry(widget.rect())
    overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
    effect = QGraphicsOpacityEffect(overlay)
    overlay.setGraphicsEffect(effect)
    overlay.show()
    overlay.raise_()
    animation = QPropertyAnimation(effect, b"opacity", overlay)
    animation.setStartValue(1.0)
    animation.setEndValue(0.0)
    animation.setDuration(duration)
    animation.setEasingCurve(QEasingCurve.OutCubic)
    animation.finished.connect(overlay.deleteLater)
    animation.start(QAbstractAnimation.DeleteWhenStopped)


def reveal(widget: QWidget, duration: int = Motion.BASE) -> None:
    """Show a widget by growing its height from zero."""
    widget.setMaximumHeight(16777215)
    widget.show()
    if not Motion.enabled:
        return
    target = max(widget.sizeHint().height(), widget.minimumSizeHint().height())
    widget.setMaximumHeight(0)
    animate_value(widget, 0, target, lambda value: widget.setMaximumHeight(int(value)), duration,
                  on_finished=lambda: widget.setMaximumHeight(16777215))


def fade_in_window(window: QWidget, duration: int = Motion.FAST) -> None:
    """Fade a top-level window in when it is shown."""
    if not Motion.enabled:
        return
    window.setWindowOpacity(0.0)
    animate_value(window, 0.0, 1.0, window.setWindowOpacity, duration,
                  on_finished=lambda: window.setWindowOpacity(1.0))
