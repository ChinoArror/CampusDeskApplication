from typing import Optional, Dict

import requests
from PyQt5.QtCore import pyqtSignal

from gmis.lesson_detail import GraduateLessonDetail
from gmis.score import GraduateScore
from gste.judge import GraduateAutoJudge, GraduateQuestionnaire, GraduateQuestionnaireData
from .ProcessWidget import ProcessThread
from ..sessions.gmis_session import GMISSession
from ..sessions.gste_session import GSTESession
from ..utils import Account, logger, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError

from auth import ServerError
from enum import Enum


class GraduateJudgeChoice(Enum):
    #
    GET_COURSES = 0
    #
    GET_DATA = 1
    #
    JUDGE = 2
    #
    JUDGE_ALL = 3


class GraduateJudgeThread(ProcessThread):
    #
    questionnaires = pyqtSignal(list, list)
    #
    questionnaireData = pyqtSignal(GraduateQuestionnaireData)
    submitSuccess = pyqtSignal()
    editSuccess = pyqtSignal()
    allSubmitSuccess = pyqtSignal()

    def __init__(self, account: Account, choice: GraduateJudgeChoice, parent=None):
        super().__init__(parent)
        self.account = account
        self.choice = choice
        #
        self.questionnaire: Optional[GraduateQuestionnaire] = None
        #
        self.questionnaire_data: Optional[GraduateQuestionnaireData] = None
        #
        self.score: int = 3
        #
        self.answer_dict: Optional[Dict[str, str]] = None
        #
        self.single_answer: str = '\u65e0'

    @property
    def session(self) -> GSTESession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.account.session_manager.get_session("gste")

    @property
    def gmis_session(self) -> GMISSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.account.session_manager.get_session("gmis")

    def login(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u8bc4\u6559\u7cfb\u7edf...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        self.messageChanged.emit(self.tr('\u767b\u5f55\u8bc4\u6559\u7cfb\u7edf\u6210\u529f\u3002'))

    def run(self):
        #
        self.can_run = True
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u60a8\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return

        self.progressChanged.emit(0)
        try:
            #
            if self.session.has_login and self.session.validate_login():
                #
                util = GraduateAutoJudge(self.session)
            else:
                self.login()
                #
                self.setIndeterminate.emit(False)
                self.progressChanged.emit(0)
                util = GraduateAutoJudge(self.session)
                if not self.can_run:
                    self.canceled.emit()
                    return
            #
            if not self.can_run:
                self.canceled.emit()
                return

            if self.choice == GraduateJudgeChoice.GET_COURSES:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u53d6\u95ee\u5377\u4fe1\u606f...'))
                self.progressChanged.emit(50)
                questionnaires = util.getQuestionnaires()
                #
                unfinished = [one for one in questionnaires if one.ASSESSMENT == "allow"]
                finished = [one for one in questionnaires if one.ASSESSMENT == "already"]
                #
                self.progressChanged.emit(100)
                self.questionnaires.emit(unfinished, finished)
                self.hasFinished.emit()
            elif self.choice == GraduateJudgeChoice.GET_DATA:
                if self.questionnaire is None:
                    self.error.emit("", '\u9519\u8bef\uff1a\u6ca1\u6709\u9700\u8981\u83b7\u5f97\u6570\u636e\u7684\u8bbe\u7f6e\u95ee\u5377')
                    self.canceled.emit()
                    return
                self.progressChanged.emit(50)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97\u95ee\u5377\u9898\u76ee...'))
                data = util.getQuestionnaireData(questionnaire=self.questionnaire)
                self.questionnaireData.emit(data)
                self.hasFinished.emit()
            elif self.choice == GraduateJudgeChoice.JUDGE:
                if self.questionnaire is None:
                    self.error.emit("", '\u9519\u8bef\uff1a\u6ca1\u6709\u9700\u8981\u8bc4\u6559\u7684\u8bbe\u7f6e\u95ee\u5377')
                    self.canceled.emit()
                    return
                if self.questionnaire_data is None:
                    self.error.emit("", '\u9519\u8bef\uff1a\u6ca1\u6709\u9700\u8981\u8bc4\u6559\u7684\u8bbe\u7f6e\u95ee\u5377\u6570\u636e')
                    self.canceled.emit()
                    return

                #
                #
                self.progressChanged.emit(30)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u7814\u7a76\u751f\u7ba1\u7406\u4fe1\u606f\u7cfb\u7edf...'))
                self.gmis_session.ensure_login(
                    self.account.username,
                    self.account.password,
                    account=self.account,
                    mfa_provider=self.account.session_manager.mfa_provider,
                )

                if not self.can_run:
                    self.canceled.emit()
                    return
                #
                self.progressChanged.emit(50)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97\u8bfe\u7a0b\u57fa\u672c\u4fe1\u606f...'))
                gmis_util = GraduateLessonDetail(self.gmis_session)
                basic_info = gmis_util.lesson_detail(self.questionnaire.KCBH)

                if not self.can_run:
                    self.canceled.emit()
                    return

                self.progressChanged.emit(70)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97\u8bfe\u7a0b\u7c7b\u578b\u4fe1\u606f...'))
                score_util = GraduateScore(self.gmis_session)
                all_courses = score_util.all_course_info()
                for lesson in all_courses:
                    if lesson["courseName"] == self.questionnaire.KCMC:
                        if lesson["type"] == '\u5b66\u4f4d\u8bfe\u7a0b':
                            is_main_course = True
                        else:
                            is_main_course = False
                        break
                else:
                    #
                    is_main_course = False
                #
                util.completeQuestionnaire(self.questionnaire, self.questionnaire_data, basic_info, self.score, self.answer_dict, is_main_course)

                self.progressChanged.emit(90)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u63d0\u4ea4\u95ee\u5377...'))
                util.submitQuestionnaire(self.questionnaire, self.questionnaire_data)
                self.submitSuccess.emit()
                self.hasFinished.emit()
            elif self.choice == GraduateJudgeChoice.JUDGE_ALL:
                #
                #
                self.progressChanged.emit(5)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u7814\u7a76\u751f\u7ba1\u7406\u4fe1\u606f\u7cfb\u7edf...'))
                self.gmis_session.ensure_login(
                    self.account.username,
                    self.account.password,
                    account=self.account,
                    mfa_provider=self.account.session_manager.mfa_provider,
                )
                gmis_util = GraduateLessonDetail(self.gmis_session)

                if not self.can_run:
                    self.canceled.emit()
                    return

                self.progressChanged.emit(10)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97\u5168\u90e8\u8bfe\u7a0b\u7c7b\u578b\u4fe1\u606f...'))
                score_util = GraduateScore(self.gmis_session)
                all_courses = score_util.all_course_info()

                if not self.can_run:
                    self.canceled.emit()
                    return

                #
                self.progressChanged.emit(15)
                self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u53d6\u5168\u90e8\u95ee\u5377\u4fe1\u606f...'))
                all_questionnaires = util.getQuestionnaires()
                all_questionnaires = [one for one in all_questionnaires if one.ASSESSMENT == "allow"]

                step = 0
                for questionnaire in all_questionnaires:
                    step += 1
                    #
                    self.progressChanged.emit(15 + int(85 * step / (len(all_questionnaires) * 3)))
                    #
                    self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97 ') + questionnaire.KCMC + "-" + questionnaire.JSXM + self.tr(' \u95ee\u5377\u7684\u5185\u5bb9...'))
                    data = util.getQuestionnaireData(questionnaire=questionnaire)

                    if not self.can_run:
                        self.canceled.emit()
                        return

                    step += 1
                    #
                    self.progressChanged.emit(15 + int(85 * step / (len(all_questionnaires) * 3)))
                    self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97 ') + questionnaire.KCMC + self.tr(' \u8bfe\u7a0b\u7684\u57fa\u672c\u4fe1\u606f...'))
                    basic_info = gmis_util.lesson_detail(questionnaire.KCBH)

                    if not self.can_run:
                        self.canceled.emit()
                        return

                    #
                    for lesson in all_courses:
                        if lesson["courseName"] == questionnaire.KCMC:
                            if lesson["type"] == '\u5b66\u4f4d\u8bfe\u7a0b':
                                is_main_course = True
                            else:
                                is_main_course = False
                            break
                    else:
                        is_main_course = False

                    step += 1
                    #
                    #
                    data.set_all_textarea(self.single_answer)
                    #
                    util.completeQuestionnaire(questionnaire, data, basic_info, self.score, self.answer_dict, is_main_course)
                    self.progressChanged.emit(15 + int(85 * step / (len(all_questionnaires) * 3)))
                    self.messageChanged.emit(self.tr('\u6b63\u5728\u63d0\u4ea4 ') + questionnaire.KCMC + "-" + questionnaire.JSXM + self.tr(' \u95ee\u5377...'))
                    util.submitQuestionnaire(questionnaire, data)

                    if not self.can_run:
                        self.canceled.emit()
                        return

                self.allSubmitSuccess.emit()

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
            logger.info('MFA \u9a8c\u8bc1\u5df2\u53d6\u6d88\uff1a%s', e)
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
