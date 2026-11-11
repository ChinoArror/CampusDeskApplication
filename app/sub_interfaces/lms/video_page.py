from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import QUrl, Qt
from PyQt5.QtMultimedia import QMediaContent
from PyQt5.QtWidgets import QFrame, QSizePolicy, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, TitleLabel
from qfluentwidgets.multimedia import VideoWidget

from .common import format_replay_video_label, safe_text


class LMSVideoPage(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("videoPage")

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 8, 12, 20)
        layout.setAlignment(Qt.AlignTop)

        self.videoTitleLabel = TitleLabel("-", self)
        self.videoTitleLabel.setWordWrap(True)
        self.videoTitleLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        self.videoLabel = BodyLabel("-", self)
        self.videoLabel.setWordWrap(True)
        self.videoLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        self.videoHintLabel = CaptionLabel(self.tr('\u4f7f\u7528\u601d\u6e90\u5b66\u5802\u56de\u653e\u94fe\u63a5\u5728\u7ebf\u64ad\u653e\u5f53\u524d\u89c6\u9891'), self)
        self.videoHintLabel.setWordWrap(True)
        self.videoHintLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.videoHintLabel.setTextColor("#606060", "#d2d2d2")

        self.usageHintLabel = CaptionLabel(self.tr('\u5c06\u9f20\u6807\u79fb\u51fa\u89c6\u9891\u533a\u57df\u53ef\u4ee5\u9690\u85cf\u63a7\u5236\u680f'), self)
        self.usageHintLabel.setWordWrap(True)
        self.usageHintLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.usageHintLabel.setTextColor("#606060", "#d2d2d2")

        self.videoWidget = VideoWidget(self)
        self.videoWidget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.videoWidget.setMinimumHeight(420)

        layout.addWidget(self.videoTitleLabel)
        layout.addWidget(self.videoLabel)
        layout.addWidget(self.videoHintLabel)
        layout.addWidget(self.usageHintLabel)
        layout.addWidget(self.videoWidget, stretch=1)

    def setReplayVideo(self, video_info: dict, activity_name: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        label = format_replay_video_label(video_info.get("label"))
        play_url = str(video_info.get("download_url") or "").strip()

        self.videoTitleLabel.setText(safe_text(activity_name))
        if label == "-":
            self.videoLabel.setText(self.tr('\u5f53\u524d\u89c6\u9891\uff1a\u5728\u7ebf\u67e5\u770b'))
        else:
            self.videoLabel.setText(self.tr('\u5f53\u524d\u89c6\u9891\uff1a{0}').format(label))

        self.stopPlayback()
        if play_url:
            self.videoWidget.setVideo(QUrl(play_url))
            self.videoWidget.play()

    def stopPlayback(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.videoWidget.stop()
        self.videoWidget.player.setMedia(QMediaContent())

    def reset(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.stopPlayback()
        self.videoTitleLabel.setText("-")
        self.videoLabel.setText("-")

    def hideEvent(self, event) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.stopPlayback()
        super().hideEvent(event)
