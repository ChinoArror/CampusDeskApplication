"""Small, optional animations built on Qt's animation framework.

Every helper applies the end state immediately when motion is disabled, so
behavior never depends on an animation finishing.
"""

from PyQt5.QtCore import QAbstractAnimation, QEasingCurve, QVariantAnimation


class Motion:
    enabled = True
    FAST = 140
    BASE = 200
    SLOW = 280


def animate_value(owner, start, end, on_value, duration: int = Motion.BASE,
                  easing=QEasingCurve.OutCubic, on_finished=None) -> QVariantAnimation | None:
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
