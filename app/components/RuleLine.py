#
#
#
#
import enum

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout
from qfluentwidgets import ComboBox, LineEdit, BodyLabel, TransparentToolButton, FluentIcon

from notification.filter import TitleIncludeFilter, TitleExcludeFilter, TagIncludeFilter, TagExcludeFilter, Filter


class Subject(enum.Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    TITLE = '\u6807\u9898'
    TAG = '\u6807\u7b7e'


class Predicate(enum.Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    CONTAINS = '\u5305\u542b'
    NOT_CONTAINS = '\u4e0d\u5305\u542b'


#
#
#
TEXT_CLASS_DICTION = {
    (Subject.TITLE, Predicate.CONTAINS): TitleIncludeFilter,
    (Subject.TITLE, Predicate.NOT_CONTAINS): TitleExcludeFilter,
    (Subject.TAG, Predicate.CONTAINS): TagIncludeFilter,
    (Subject.TAG, Predicate.NOT_CONTAINS): TagExcludeFilter
}


#
#
CLASS_TEXT_DICTION = {
    TitleIncludeFilter: (Subject.TITLE, Predicate.CONTAINS, lambda filter_: filter_.title),
    TitleExcludeFilter: (Subject.TITLE, Predicate.NOT_CONTAINS, lambda filter_: filter_.title),
    TagIncludeFilter: (Subject.TAG, Predicate.CONTAINS, lambda filter_: filter_.tag),
    TagExcludeFilter: (Subject.TAG, Predicate.NOT_CONTAINS, lambda filter_: filter_.tag),
}


class RuleLine(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    deleted = pyqtSignal(object)

    def __init__(self, filter_=None, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.filter = filter_

        self.hBoxLayout = QHBoxLayout(self)
        self.hBoxLayout.setSpacing(12)
        self.subjectBox = ComboBox(self)
        for subject in Subject:
            self.subjectBox.addItem(self.tr(subject.value), userData=subject)

        self.predicateBox = ComboBox(self)
        for predicate in Predicate:
            self.predicateBox.addItem(self.tr(predicate.value), userData=predicate)

        self.objectBox = LineEdit(self)
        self.objectBox.setPlaceholderText(self.tr('\u8bf7\u8f93\u5165'))

        self.continueLabel = BodyLabel(self.tr('\u4e14'), self)
        self.deleteButton = TransparentToolButton(FluentIcon.DELETE, self)
        self.deleteButton.clicked.connect(lambda: self.deleted.emit(self))

        self.hBoxLayout.addWidget(self.subjectBox)
        self.hBoxLayout.addWidget(self.predicateBox)
        self.hBoxLayout.addWidget(self.objectBox)
        self.hBoxLayout.addWidget(self.continueLabel)
        self.hBoxLayout.addWidget(self.deleteButton)

        if filter_ is not None:
            try:
                subject, predicate, object_ = CLASS_TEXT_DICTION[type(filter_)]
                self.subjectBox.setCurrentText(self.tr(subject.value))
                self.predicateBox.setCurrentText(self.tr(predicate.value))
                self.objectBox.setText(object_(filter_))
            except KeyError:
                pass

    def get_representation(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        subject = self.subjectBox.currentData()
        predicate = self.predicateBox.currentData()
        object_ = self.objectBox.text()
        if not object_:
            self.objectBox.setError(True)
            self.objectBox.setFocus()
            return None

        return TEXT_CLASS_DICTION[(subject, predicate)](object_)
