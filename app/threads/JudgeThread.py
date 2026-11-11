from enum import Enum
from typing import Optional

import requests
from PyQt5.QtCore import pyqtSignal

from .ProcessWidget import ProcessThread
from ..sessions.qms_session import QMSSession
from ..utils import Account, logger, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError
from auth import ServerError
from jwxt import QuestionnaireTemplate
from qms import QMSAutoJudge, QMSError, QMSQuestionnaire


class JudgeChoice(Enum):
    GET_COURSES = 0
    JUDGE = 1
    EDIT = 2
    JUDGE_ALL = 3


class JudgeThread(ProcessThread):
    questionnaires = pyqtSignal(list, list)
    submitSuccess = pyqtSignal()
    editSuccess = pyqtSignal()

    def __init__(self, account: Account, choice: JudgeChoice, parent=None):
        super().__init__(parent)
        self.account = account
        self.choice = choice
        self.judge_: Optional[QMSAutoJudge] = None
        self.questionnaire: Optional[QMSQuestionnaire] = None
        self.score: int = 100
        self.msgAll: str = ""
        self.scoreAll = None

    @property
    def session(self) -> QMSSession:
        return self.account.session_manager.get_session("qms")

    def login(self) -> bool:
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u5b66\u751f\u8bc4\u6559\u7cfb\u7edf...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        self.messageChanged.emit(self.tr('\u6b63\u5728\u8fdb\u5165\u5b66\u751f\u8bc4\u6559\u7cfb\u7edf...'))
        self.judge_ = QMSAutoJudge(self.session)
        self.setIndeterminate.emit(False)
        return True

    @staticmethod
    def _score_percent(score) -> int:
        if score is None:
            return 100
        if isinstance(score, QuestionnaireTemplate.Score):
            return QuestionnaireTemplate.score_to_int(score)
        if isinstance(score, int) and 0 <= score <= 3:
            return {3: 100, 2: 80, 1: 60, 0: 40}[score]
        try:
            return max(0, min(100, int(score)))
        except (TypeError, ValueError):
            return 100

    def _submit_questionnaire(self, questionnaire: QMSQuestionnaire, submit: bool = True) -> bool:
        self.setIndeterminate.emit(False)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u63d0\u4ea4\u8bc4\u6559...') if submit else self.tr('\u6b63\u5728\u4fdd\u5b58\u8bc4\u6559...'))
        self.progressChanged.emit(30)
        result, msg = self.judge_.save_answers(
            questionnaire,
            self._score_percent(self.score),
            self.msgAll,
            submit=submit,
        )
        self.progressChanged.emit(100)
        if not result:
            self.error.emit(self.tr('\u63d0\u4ea4\u5931\u8d25') if submit else self.tr('\u4fdd\u5b58\u5931\u8d25'), msg)
            return False
        return True

    def judge(self) -> bool:
        return self._submit_questionnaire(self.questionnaire, True)

    def edit(self) -> bool:
        if self.questionnaire is None:
            self.error.emit(self.tr('\u65e0\u6cd5\u7f16\u8f91'), self.tr('\u672a\u627e\u5230\u5f85\u7f16\u8f91\u7684\u95ee\u5377'))
            return False
        if self.questionnaire.finished:
            self.messageChanged.emit(self.tr('\u6b63\u5728\u64a4\u56de\u5df2\u63d0\u4ea4\u7684\u8bc4\u6559...'))
            ok, msg = self.judge_.recall(self.questionnaire)
            if not ok:
                self.error.emit(self.tr('\u64a4\u56de\u5931\u8d25'), msg)
                return False
            unfinished, _ = self.judge_.get_questionnaires()
            for item in unfinished:
                if item.course_id == self.questionnaire.course_id and item.BPJS == self.questionnaire.BPJS:
                    self.questionnaire = item
                    break
        return self._submit_questionnaire(self.questionnaire, True)

    def judge_all(self) -> bool:
        self.setIndeterminate.emit(False)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u53d6\u6240\u6709\u5f85\u8bc4\u6559\u8bfe\u7a0b...'))
        self.progressChanged.emit(10)
        questionnaires, _ = self.judge_.get_questionnaires()
        if not questionnaires:
            self.error.emit(self.tr('\u6ca1\u6709\u5f85\u8bc4\u6559\u8bfe\u7a0b'), self.tr('\u6240\u6709\u8bfe\u7a0b\u5df2\u7ecf\u5b8c\u6210\u8bc4\u6559'))
            return False
        total = len(questionnaires)
        success = 0
        failures: list[str] = []
        for index, questionnaire in enumerate(questionnaires):
            if not self.can_run:
                return False
            self.messageChanged.emit(self.tr(f"\u6b63\u5728\u8bc4\u6559\u7b2c{index + 1}/{total}\u95e8\uff1a{questionnaire.course_name}"))
            self.progressChanged.emit(10 + int(80 * index / total))
            try:
                result, msg = self.judge_.save_answers(
                    questionnaire,
                    self._score_percent(self.scoreAll),
                    self.msgAll,
                    submit=True,
                )
            except Exception as exc:
                result, msg = False, str(exc)
            if result:
                success += 1
            else:
                failures.append(f"{questionnaire.course_name}\uff08{questionnaire.BPJS}\uff09\uff1a{msg}")
                logger.warning('QMS \u8bc4\u6559\u5931\u8d25\uff1a%s %s', questionnaire.course_name, msg)
        self.progressChanged.emit(100)
        if failures:
            details = "\n".join(failures[:10])
            if len(failures) > 10:
                details += f"\n\u2026\u2026\u53e6\u6709 {len(failures) - 10} \u95e8\u5931\u8d25"
            self.error.emit(
                self.tr('\u90e8\u5206\u8bfe\u7a0b\u8bc4\u6559\u5931\u8d25'),
                self.tr(f"\u6210\u529f {success}/{total} \u95e8\n{details}"),
            )
            return False
        self.messageChanged.emit(self.tr(f"\u5168\u90e8\u8bc4\u6559\u5b8c\u6210\uff0c\u5171 {success} \u95e8\u8bfe\u7a0b"))
        return True

    def run(self):
        self.can_run = True
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u60a8\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return
        self.progressChanged.emit(0)
        try:
            self.login()
            if self.choice == JudgeChoice.GET_COURSES:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u53d6\u8bc4\u6559\u4efb\u52a1...'))
                self.progressChanged.emit(50)
                unfinished, finished = self.judge_.get_questionnaires()
                self.progressChanged.emit(100)
                self.questionnaires.emit(unfinished, finished)
                self.hasFinished.emit()
            elif self.choice == JudgeChoice.JUDGE:
                if not self.judge():
                    self.canceled.emit()
                    return
                self.submitSuccess.emit()
                self.hasFinished.emit()
            elif self.choice == JudgeChoice.EDIT:
                if not self.edit():
                    self.canceled.emit()
                    return
                self.editSuccess.emit()
                self.hasFinished.emit()
            elif self.choice == JudgeChoice.JUDGE_ALL:
                if not self.judge_all():
                    self.canceled.emit()
                    return
                self.submitSuccess.emit()
                self.hasFinished.emit()
            else:
                raise ValueError(self.tr('\u672a\u77e5\u9009\u9879'))
        except QRCodeLoginCancelledError as e:
            logger.info('\u4e8c\u7ef4\u7801\u767b\u5f55\u5df2\u53d6\u6d88\uff1a%s', e)
            self.error.emit(self.tr('\u626b\u7801\u767b\u5f55\u5df2\u53d6\u6d88'), self.tr('\u5df2\u53d6\u6d88\u626b\u7801\u767b\u5f55\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
            self.canceled.emit()
        except QRCodeLoginUnavailableError as e:
            logger.error('\u4e8c\u7ef4\u7801\u767b\u5f55\u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
            self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), str(e))
            self.canceled.emit()
        except MFACancelledError as e:
            logger.info('\u5b89\u5168\u9a8c\u8bc1\u5df2\u53d6\u6d88\uff1a%s', e)
            self.error.emit(self.tr('\u5b89\u5168\u9a8c\u8bc1\u5df2\u53d6\u6d88'), self.tr('\u5df2\u53d6\u6d88\u5b89\u5168\u9a8c\u8bc1\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
            self.canceled.emit()
        except MFAUnavailableError as e:
            logger.error('MFA \u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
            self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), str(e))
            self.canceled.emit()
        except ServerError as e:
            logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
            if e.code == 102:
                self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), self.tr('\u9700\u8981\u8fdb\u884c\u4e24\u6b65\u9a8c\u8bc1\uff0c\u8bf7\u524d\u5f80\u8d26\u6237\u754c\u9762\uff0c\u9009\u62e9\u5bf9\u5e94\u8d26\u6237\u8fdb\u884c\u9a8c\u8bc1\u3002'))
                request_mfa(self.account)
            else:
                self.error.emit(self.tr('\u670d\u52a1\u5668\u9519\u8bef'), e.message)
            self.canceled.emit()
        except QMSError as e:
            logger.error('QMS \u63a5\u53e3\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u8bc4\u6559\u7cfb\u7edf\u9519\u8bef'), str(e))
            self.canceled.emit()
        except requests.ConnectionError:
            logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u65e0\u7f51\u7edc\u8fde\u63a5'), self.tr('\u8bf7\u68c0\u67e5\u7f51\u7edc\u8fde\u63a5\uff0c\u7136\u540e\u91cd\u8bd5\u3002'))
            self.canceled.emit()
        except requests.RequestException as e:
            logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u7f51\u7edc\u9519\u8bef'), str(e))
            self.canceled.emit()
        except Exception as e:
            logger.error('\u5176\u4ed6\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u5176\u4ed6\u9519\u8bef'), str(e))
            self.canceled.emit()
