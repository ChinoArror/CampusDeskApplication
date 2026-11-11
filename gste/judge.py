#
from dataclasses import dataclass
from typing import List, Optional, Dict, Any, Set, Tuple
import re
import json
import os

import requests

from auth import ServerError


@dataclass
class GraduateQuestionnaire:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    ASSESSMENT: str # already / allow
    #
    BJID: str
    #
    BJMC: str
    #
    DATA_JXB_ID: int
    #
    DATA_JXB_JS_ID: int
    #
    JSBH: str
    #
    JSXM: str
    #
    JXB_SJ_OK: str # yes / no
    #
    KCBH: str
    #
    KCMC: str
    #
    KCYWMC: str
    #
    KKDW: str
    #
    LANG: str # cn / en
    #
    SKLS_DUTY: str #
    #
    TERMCODE: str
    #
    TERMNAME: str


def generate_param_from_questionnaire(q: GraduateQuestionnaire) -> Dict[str, str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return {
        "assessment": q.ASSESSMENT,
        "bjid": q.BJID,
        "bjmc": q.BJMC,
        "data_jxb_id": str(q.DATA_JXB_ID),
        "data_jxb_js_id": str(q.DATA_JXB_JS_ID),
        "jsbh": q.JSBH,
        "jsxm": q.JSXM,
        "jxb_sj_ok": q.JXB_SJ_OK,
        "kcbh": q.KCBH,
        "kcmc": q.KCMC,
        "kcywmc": q.KCYWMC,
        "kkdw": q.KKDW,
        "lang": q.LANG,
        "skls_duty": q.SKLS_DUTY,
        "termcode": q.TERMCODE,
        "termname": q.TERMNAME,
    }


@dataclass
class GraduateQuestionItem:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    id: str
    name: str
    view: str
    options: Optional[List[Dict[str, Any]]] = None


class GraduateQuestionnaireData:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, questions: List[GraduateQuestionItem], *, meta: Optional[Dict[str, Any]] = None, required_ids: Optional[Set[str]] = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.questions = questions
        self.meta: Dict[str, Any] = meta or {}
        self.required_ids: Set[str] = required_ids or set()
        #
        self.answers: Dict[str, Any] = {}
        #
        self._by_id: Dict[str, GraduateQuestionItem] = {q.id: q for q in self.questions}
        self._names_map: Dict[str, List[GraduateQuestionItem]] = {}
        for q in self.questions:
            key = self._norm(q.name)
            self._names_map.setdefault(key, []).append(q)

    @staticmethod
    def parse_assessment_html_with_meta(html: str) -> Tuple[List[GraduateQuestionItem], Dict[str, Any], Set[str]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        form_obj = _extract_form_object_from_html(html)
        if not form_obj:
            return [], {}, set()

        questions: List[GraduateQuestionItem] = []
        meta: Dict[str, Any] = {}

        def walk(node: Any):
            if isinstance(node, dict):
                view = str(node.get("view", ""))
                hidden = node.get("hidden") in (True, "true", "True")
                if hidden and view in {"text", "hidden"}:
                    key = node.get("id") or node.get("name")
                    if key:
                        meta[str(key)] = node.get("value")
                elif view in {"radio", "textarea", "text", "select"} and not hidden:
                    qid = node.get("id") or node.get("name")
                    qname = node.get("label") or node.get("value")
                    options = node.get("options")
                    if (view == "radio" and not qname) or view == "textarea":
                        parent_cols = node.get(_PARENT_COLS_KEY, None)
                        idx_in_parent = node.get(_INDEX_IN_PARENT_KEY, None)
                        if isinstance(parent_cols, list) and isinstance(idx_in_parent, int):
                            if view == "textarea" and idx_in_parent - 1 >= 0:
                                prev = parent_cols[idx_in_parent - 1]
                                if isinstance(prev, dict):
                                    qname = prev.get("value") or prev.get("label")
                            if view == "radio" and not qname:
                                for cand in parent_cols:
                                    if isinstance(cand, dict) and cand.get("view") == "label":
                                        qname = cand.get("label") or cand.get("value")
                                        if qname:
                                            break
                    if qid and qname:
                        questions.append(GraduateQuestionItem(id=str(qid), name=str(qname), view=view, options=options))
                for key in ("elements", "rows", "cols"):
                    if key in node and isinstance(node[key], list):
                        arr = node[key]
                        if key == "cols":
                            for i, child in enumerate(arr):
                                if isinstance(child, dict):
                                    child[_PARENT_COLS_KEY] = arr
                                    child[_INDEX_IN_PARENT_KEY] = i
                        for child in arr:
                            walk(child)
            elif isinstance(node, list):
                for child in node:
                    walk(child)

        walk(form_obj)
        required_ids: Set[str] = set()
        rules = form_obj.get("rules")
        if isinstance(rules, dict):
            required_ids = set(map(str, rules.keys()))
        return questions, meta, required_ids

    @classmethod
    def from_html(cls, html: str) -> "GraduateQuestionnaireData":
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        items, meta, required_ids = cls.parse_assessment_html_with_meta(html)
        return cls(questions=items, meta=meta, required_ids=required_ids)

    #
    @staticmethod
    def _norm(text: str) -> str:
        return re.sub(r"\s+", "", (text or "").strip())

    def get_question_by_id(self, qid: str) -> Optional[GraduateQuestionItem]:
        return self._by_id.get(str(qid))

    def find_questions_by_name(self, name: str) -> List[GraduateQuestionItem]:
        key = self._norm(name)
        exact = self._names_map.get(key, [])
        if exact:
            return exact
        #
        res: List[GraduateQuestionItem] = []
        for k, arr in self._names_map.items():
            if key and key in k:
                res += arr
        return res

    def _choose_option_value(self, q: GraduateQuestionItem, desired: Any) -> Optional[str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not q.options:
            return str(desired) if desired is not None else None
        #
        opts = q.options or []
        desired_str = None if desired is None else str(desired)
        if desired_str:
            #
            for op in opts:
                if str(op.get("id")) == desired_str:
                    return str(op.get("id"))
            #
            for op in opts:
                if str(op.get("value")) == desired_str:
                    return str(op.get("id"))
            #
            for op in opts:
                if desired_str in str(op.get("value")):
                    return str(op.get("id"))
        #
        #
        best_labels = ['\u4f18', '\u662f', '\u6709']
        for label in best_labels:
            for op in opts:
                if label in str(op.get("value", "")):
                    return str(op.get("id"))
        #
        def to_num(x: Any) -> Optional[float]:
            try:
                return float(str(x))
            except Exception:
                return None
        best = None
        best_score = None
        for op in opts:
            cand = to_num(op.get("id"))
            if cand is None:
                cand = to_num(op.get("value"))
            if cand is not None and (best_score is None or cand > best_score):
                best, best_score = op, cand
        if best is not None:
            return str(best.get("id"))
        #
        return str(opts[0].get("id")) if opts else None

    def set_answer_by_id(self, qid: str, value: Any) -> None:
        q = self.get_question_by_id(qid)
        if not q:
            raise KeyError(f"Question id not found: {qid}")
        if q.view in {"radio", "select"}:
            picked = self._choose_option_value(q, value)
            if picked is None:
                raise ValueError(f"No option matched for question {qid}")
            self.answers[q.id] = picked
        else:
            self.answers[q.id] = value

    def set_answer_by_name(self, name: str, value: Any, *, allow_multiple: bool = False) -> None:
        matches = self.find_questions_by_name(name)
        if not matches:
            raise KeyError(f"Question name not found: {name}")
        if not allow_multiple and len(matches) > 1:
            raise ValueError(f"Multiple questions matched name '{name}', set allow_multiple=True or disambiguate.")
        for q in matches:
            if q.view in {"radio", "select"}:
                picked = self._choose_option_value(q, value)
                if picked is None:
                    raise ValueError(f"No option matched for question '{q.name}'")
                self.answers[q.id] = picked
            else:
                self.answers[q.id] = value

    def set_all_textarea(self, value: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for q in self.questions:
            if q.view == "textarea":
                self.answers[q.id] = value

    def set_many(self, *, by_id: Optional[Dict[str, Any]] = None, by_name: Optional[Dict[str, Any]] = None, allow_multiple: bool = False) -> None:
        by_id = by_id or {}
        by_name = by_name or {}
        for k, v in by_id.items():
            self.set_answer_by_id(k, v)
        for k, v in by_name.items():
            self.set_answer_by_name(k, v, allow_multiple=allow_multiple)

    def autofill(self, *, default_text: str = '\u65e0', text_templates: Optional[Dict[str, str]] = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        text_templates = text_templates or {}
        for q in self.questions:
            if q.id in self.answers:
                continue  #
            if q.view in {"radio", "select"}:
                self.answers[q.id] = self._choose_option_value(q, None)
            else:
                #
                picked = None
                for k, tpl in text_templates.items():
                    if self._norm(k) in self._norm(q.name):
                        picked = tpl
                        break
                self.answers[q.id] = picked if picked is not None else default_text

    def unanswered_required(self) -> Set[str]:
        return {qid for qid in self.required_ids if qid not in self.answers}


#
_PARENT_COLS_KEY = "__parent_cols__"
_INDEX_IN_PARENT_KEY = "__index_in_parent__"


def _extract_form_object_from_html(html: str) -> Optional[Dict[str, Any]]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if not html:
        return None

    anchor = html.find("pjzbApp.form")
    if anchor < 0:
        return None
    eq = html.find("=", anchor)
    if eq < 0:
        return None
    #
    start = html.find("{", eq)
    if start < 0:
        return None

    #
    depth = 0
    in_str = False
    esc = False
    end = None
    for i in range(start, len(html)):
        ch = html[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
    if end is None:
        return None

    obj_text = html[start:end]

    #
    obj_text = re.sub(r":\s*webix\.rules\.isNotEmpty", ": \"isNotEmpty\"", obj_text)

    try:
        return json.loads(obj_text)
    except json.JSONDecodeError:
        cleaned = re.sub(r",\s*([}\]])", r"\1", obj_text)
        try:
            return json.loads(cleaned)
        except Exception:
            return None


class GraduateAutoJudge:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

    def getQuestionnaires(self) -> List[GraduateQuestionnaire]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._get("http://gste.xjtu.edu.cn/app/sshd4Stu/list.do")
        data = response.json()
        #
        return [GraduateQuestionnaire(**{k.upper(): v for k, v in one.items()}) for one in data]

    def getQuestionnaireData(self, questionnaire: GraduateQuestionnaire) -> GraduateQuestionnaireData:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        params = generate_param_from_questionnaire(questionnaire)
        response = self._get("http://gste.xjtu.edu.cn/app/student/genForm.do", params=params)
        data = response.text
        return GraduateQuestionnaireData.from_html(data)

    @staticmethod
    def completeQuestionnaire(questionnaire: GraduateQuestionnaire, questionnaire_data: GraduateQuestionnaireData, basic_info: Dict, score: int, answers: Dict[str, str], is_main_course=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        score = min(score, 3)
        score = max(score, 0)
        #
        questionnaire_data.set_answer_by_name('\u8bfe\u7a0b\u540d\u79f0', questionnaire.KCMC)
        questionnaire_data.set_answer_by_name('\u4e0a\u8bfe\u6559\u5e08', questionnaire.JSXM)
        #
        #
        #
        if basic_info['\u8bfe\u7a0b\u6559\u6750'] and basic_info['\u8bfe\u7a0b\u6559\u6750'][0]['\u6559\u7a0b\u540d\u79f0'] != '\u65e0\u6307\u5b9a\u4e66\u7c4d':
            book_name: str = basic_info['\u8bfe\u7a0b\u6559\u6750'][0]['\u6559\u7a0b\u540d\u79f0']
            if '\u81ea\u7f16\u8bb2\u4e49' in book_name:
                #
                questionnaire_data.set_answer_by_name('\u6559\u6750\u60c5\u51b5', "1")
            else:
                #
                questionnaire_data.set_answer_by_name('\u6559\u6750\u60c5\u51b5', "2")
            questionnaire_data.set_answer_by_name('\u6559\u6750\u540d\u79f0', book_name)
            #
            questionnaire_data.set_answer_by_name('\u6559\u6750\u4f7f\u7528\u8bed\u8a00', '\u82f1\u6587' if book_name.isascii() else '\u4e2d\u6587')
        else:
            #
            questionnaire_data.set_answer_by_name('\u6559\u6750\u60c5\u51b5', "0")
            #
            questionnaire_data.set_answer_by_name('\u6559\u6750\u540d\u79f0', '\u65e0')
            questionnaire_data.set_answer_by_name('\u6559\u6750\u4f7f\u7528\u8bed\u8a00', '\u65e0\u6559\u6750')

        #
        language = basic_info['\u6388\u8bfe\u8bed\u8a00'].strip('\u6388\u8bfe')
        if language == '\u5168\u4e2d\u6587':
            language = '\u4e2d\u6587'
        if language not in ('\u5168\u82f1\u6587', '\u4e2d\u82f1\u6587', '\u4e2d\u6587'):
            language = '\u5176\u4ed6'
        questionnaire_data.set_answer_by_name('\u6388\u8bfe\u8bed\u8a00', language)
        #
        if is_main_course:
            questionnaire_data.set_answer_by_name('\u9009\u4fee\u60c5\u51b5', '\u5b66\u4f4d\u8bfe')
        else:
            questionnaire_data.set_answer_by_name('\u9009\u4fee\u60c5\u51b5', '\u9009\u4fee\u8bfe')
        #
        for question in questionnaire_data.questions:
            #
            if question.view == "radio" and questionnaire_data.answers.get(question.id) is None:
                questionnaire_data.set_answer_by_id(question.id,
                                                         value=('\u4e0d\u5408\u683c', '\u5408\u683c', '\u826f\u597d', '\u4f18\u79c0')[score])
            #
            if question.view == "textarea" and questionnaire_data.answers.get(question.id) is None:
                if question.id in answers:
                    questionnaire_data.set_answer_by_id(question.id, answers[question.id] or '\u65e0')
                elif question.name in answers:
                    questionnaire_data.set_answer_by_id(question.id, answers[question.name] or '\u65e0')
                else:
                    #
                    questionnaire_data.set_answer_by_id(question.id, '\u65e0')

        #
        if score == 3:
            for question in questionnaire_data.questions:
                #
                if question.view == "radio" and question.options and question.options[0].get("value") == '\u4f18\u79c0':
                    questionnaire_data.set_answer_by_id(question.id, '\u826f\u597d')
                    break

    def submitQuestionnaire(self, questionnaire: GraduateQuestionnaire, questionnaire_data: GraduateQuestionnaireData):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if questionnaire_data.unanswered_required():
            raise ValueError('\u95ee\u5377\u6ca1\u6709\u586b\u5199\u5b8c\u5168')

        form = generate_param_from_questionnaire(questionnaire)
        form.update(questionnaire_data.meta)
        form.update(questionnaire_data.answers)

        response = self._post("http://gste.xjtu.edu.cn/app/student/saveForm.do", data=form)
        data = response.json()
        if data["ok"]:
            return
        else:
            raise ServerError(data["code"], data["msg"])

    def _get(self, url, **kwargs) -> requests.Response:
        response = self.session.get(url, **kwargs)
        response.raise_for_status()
        return response

    def _post(self, url, **kwargs) -> requests.Response:
        response = self.session.post(url, **kwargs)
        response.raise_for_status()
        return response
























