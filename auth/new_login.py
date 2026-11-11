#
#
#
from __future__ import annotations

import base64
import enum
import json
import re

import requests
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
from lxml import html
from typing import Tuple, Optional, Union

from .util import get_session, ServerError, generate_fp_visitor_id, getVPNUrl



#
def extract_execution_value(html_content: str) -> Optional[str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    tree = html.fromstring(html_content)
    execution_input = tree.xpath('//input[@name="execution"]/@value')
    return execution_input[0] if execution_input else None


def extract_input_value(html_content: str, name: str) -> Optional[str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    tree = html.fromstring(html_content)
    input_value = tree.xpath(f'//input[@name="{name}"]/@value')
    return input_value[0] if input_value else None


def is_safety_verify_page(html_content: str) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    try:
        tree = html.fromstring(html_content)
    except (ValueError, html.ParserError):
        return False

    title = tree.xpath('string(//title)')
    has_safety_title = "Safety Verify" in title
    has_verify_form = bool(tree.xpath('//*[@id="fm1"]//input[@name="secState"]/@value'))
    has_execution = bool(tree.xpath('//*[@id="fm1"]//input[@name="execution"]/@value'))
    has_submit_event = bool(tree.xpath('//*[@id="fm1"]//input[@name="_eventId"]/@value'))
    has_sec_init_api = "/cas/sec/initByType" in html_content or "\\/cas\\/sec\\/initByType" in html_content
    has_safety_text = '\u9009\u62e9\u5b89\u5168\u8ba4\u8bc1' in html_content or '\u4e8c\u6b21\u8ba4\u8bc1' in html_content

    return has_verify_form and has_execution and has_submit_event and (
        has_safety_title or has_sec_init_api or has_safety_text
    )


def extract_account_choices(html_content: str) -> Optional[list[dict[str, str]]]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    tree = html.fromstring(html_content)

    #
    account_wraps = tree.xpath('//div[@class="account-wrap"]')

    if not account_wraps:
        return None

    account_choices = []

    for wrap in account_wraps:
        #
        name_elem = wrap.xpath('.//div[@class="name"]')
        radio_elem = wrap.xpath('.//el-radio[@class="checkbox-radio"]')

        if name_elem and radio_elem:
            name = name_elem[0].text_content().strip()
            label = radio_elem[0].get('label', '')

            account_choices.append({
                'name': name,
                'label': label
            })

    return account_choices if account_choices else None


def extract_alert_message(html_content: str) -> Optional[dict[str, str | bool]]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    tree = html.fromstring(html_content)
    #
    alert_elements = tree.xpath('//el-alert')
    if not alert_elements:
        return None
    #
    alert = alert_elements[0]
    result = {
        'title': alert.get('title', ''),
        'type': alert.get('type', ''),
        'show_icon': alert.get('show-icon', '') == 'true' or alert.get('show-icon') == '',
        'text_content': alert.text_content().strip() if alert.text_content() else ''
    }
    return result


def extract_mfa_enabled(html_content: str) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    match = re.search(r'globalConfig\s*=\s*eval\(\'\(\'\s*\+\s*"(.*?)"\s*\+\s*\'\)\'\s*\);', html_content, re.DOTALL)
    #
    if not match:
        return True
    json_str = match.group(1)
    #
    json_str = json_str.encode('utf-8').decode('unicode_escape')
    try:
        config = json.loads(json_str)
        mfaEnabled = config.get('mfaEnabled', True)
        return mfaEnabled is True or mfaEnabled == 'true'
    except Exception:
        return True


class LoginState(enum.Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    REQUIRE_MFA = 0  #
    REQUIRE_CAPTCHA = 1  #
    SUCCESS = 2  #
    FAIL = 3  #
    REQUIRE_ACCOUNT_CHOICE = 4  #


class NewLogin:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    class AccountType(enum.Enum):
        UNDERGRADUATE = 0
        POSTGRADUATE = 1

    class MFAFlow(enum.Enum):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        MFA_DETECT = "mfa"
        SAFETY_VERIFY = "sec"

    class MFAContext:
        def __init__(
                self,
                new_login_instance: NewLogin,
                state: str,
                required: bool = True,
                flow: Optional[NewLogin.MFAFlow] = None):
            self._new_login = new_login_instance
            self.state = state
            self.gid: Optional[str] = None
            self.required = required
            self.flow = flow if flow is not None else new_login_instance.MFAFlow.MFA_DETECT
            self._phone_number: Optional[str] = None

        def get_phone_number(self) -> str:
            "Legacy implementation reference. See SOURCE_GUIDE.md."
            #
            if self._phone_number is not None:
                return self._phone_number

            data = self._new_login._get(f"https://login.xjtu.edu.cn/cas/{self.flow.value}/initByType/securephone",
                                        params={"state": self.state})
            data.raise_for_status()
            json_result = data.json()
            if json_result["code"] == 0:
                self.gid = json_result["data"]["gid"]
                self._phone_number = json_result["data"]["securePhone"]
                return self._phone_number
            else:
                raise ServerError(json_result["code"], '\u83b7\u5f97\u7ed1\u5b9a\u624b\u673a\u4fe1\u606f\u5931\u8d25')

        def send_verify_code(self) -> str:
            "Legacy implementation reference. See SOURCE_GUIDE.md."
            phone = self.get_phone_number()
            send_data = self._new_login._post("https://login.xjtu.edu.cn/attest/api/guard/securephone/send",
                                              json={"gid": self.gid})
            send_data.raise_for_status()
            json_result = send_data.json()
            if json_result["code"] == 0:
                return phone
            else:
                raise ServerError(json_result["code"], json_result["message"])

        def verify_phone_code(self, code: str) -> None:
            "Legacy implementation reference. See SOURCE_GUIDE.md."
            if self.gid is None:
                raise RuntimeError('\u5fc5\u987b\u5148\u53d1\u9001\u9a8c\u8bc1\u7801\u624d\u80fd\u6838\u5bf9\u9a8c\u8bc1\u7801\u3002')

            data = self._new_login._post("https://login.xjtu.edu.cn/attest/api/guard/securephone/valid",
                                         json={"gid": self.gid, "code": code})
            data.raise_for_status()
            json_result = data.json()
            if json_result["code"] != 0:
                raise ServerError(json_result["code"], json_result["message"])
            result_data = json_result.get("data")
            if isinstance(result_data, dict):
                status = result_data.get("status")
                if status is not None and status not in (2, "2"):
                    raise ServerError(500, json_result.get("message") or '\u9a8c\u8bc1\u7801\u9a8c\u8bc1\u5931\u8d25\u3002')

    UNDERGRADUATE = AccountType.UNDERGRADUATE
    POSTGRADUATE = AccountType.POSTGRADUATE

    def __init__(self, login_url: str, session=None, visitor_id=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if session is None:
            session = get_session()

        self.session = session
        #
        response = self._get(login_url,
                             allow_redirects=True)
        self.initial_login_page_html = response.text
        self.post_url = response.url
        #
        self.execution_input = extract_execution_value(response.text)
        self._already_authenticated_response: requests.Response | None = None
        initial_safety_verify = is_safety_verify_page(response.text)
        if not initial_safety_verify and self.execution_input is None and "/cas/login" not in response.url:
            self._already_authenticated_response = response
        #
        self.fp_visitor_id = visitor_id if visitor_id is not None else generate_fp_visitor_id()
        #
        self.mfa_enabled = extract_mfa_enabled(response.text)
        #
        self.fail_count = 0
        #
        self.rsa_public_key = None
        #
        self.has_login = False
        #
        self._choose_account_response = None
        #
        self._safety_verify_response: Optional[requests.Response] = None
        self._safety_verify_mfa_requested = False
        #
        self.mfa_context: Optional[NewLogin.MFAContext] = None
        if initial_safety_verify:
            self._safety_verify_response = response
        #
        self._username = None
        self._password = None
        self._jcaptcha = ""

    def isShowJCaptchaCode(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.fail_count >= 3

    def getJCaptchaCode(self) -> bytes:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        jcaptcha = self._get("https://login.xjtu.edu.cn/cas/captcha.jpg")
        return jcaptcha.content

    def saveJCaptchaCode(self, path: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        jcaptcha = self.getJCaptchaCode()
        with open(path, "wb") as f:
            f.write(jcaptcha)
            f.close()

    def login(self, username: Optional[str] = None, password: Optional[str] = None, jcaptcha: str = "",
              account_type: AccountType = POSTGRADUATE, trust_agent=True) -> Tuple[LoginState, Union[
        MFAContext, object, None]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._already_authenticated_response is not None:
            authenticated_response = self._already_authenticated_response
            self._already_authenticated_response = None
            self.has_login = True
            self.postLogin(authenticated_response)
            return LoginState.SUCCESS, self.session

        #
        if self._choose_account_response:
            return self._finish_account_choice(account_type)

        #
        if self._safety_verify_response is not None:
            if not self._safety_verify_mfa_requested:
                return self._require_safety_verify_mfa(self._safety_verify_response)
            return self._finish_safety_verify()

        if self.has_login:
            raise RuntimeError('\u5df2\u7ecf\u767b\u5f55\uff0c\u4e0d\u80fd\u91cd\u590d\u767b\u5f55\u3002\u8bf7\u91cd\u65b0\u521b\u5efa NewLogin \u5bf9\u8c61\u4ee5\u767b\u5f55\u5176\u4ed6\u8d26\u53f7\u3002')

        if username and password:
            self._username = username
            self._password = self.encrypt_password(password)
            self._jcaptcha = jcaptcha
        elif not all([self._username, self._password]):
            raise ValueError('\u9996\u6b21\u8c03\u7528 login \u65f6\u5fc5\u987b\u63d0\u4f9b username \u548c password\u3002')

        if self.isShowJCaptchaCode() and not jcaptcha and not self._jcaptcha:
            return LoginState.REQUIRE_CAPTCHA, None

        #
        #
        #
        #
        if self.mfa_enabled and not self.has_login and (self.mfa_context is None or not self.mfa_context.required):
            response = self._post("https://login.xjtu.edu.cn/cas/mfa/detect",
                                  data={"username": self._username,
                                        "password": self._password,
                                        "fpVisitorId": self.fp_visitor_id,
                                        "loginType": "passwordLogin"},
                                  headers={"Referer": self.post_url})
            try:
                data = response.json()
            except json.decoder.JSONDecodeError:
                raise ServerError(500, '\u670d\u52a1\u5668\u5728 mfa \u9a8c\u8bc1\u65f6\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u4fe1\u606f')

            state = data["data"]["state"]
            need = data["data"]["need"]
            self.mfa_context = self.MFAContext(
                self,
                state,
                required=bool(need),
                flow=self.MFAFlow.MFA_DETECT,
            )

            if need:
                return LoginState.REQUIRE_MFA, self.mfa_context

        mfa_state = self.mfa_context.state if self.mfa_context else ""

        if self.mfa_context is not None and self.mfa_context.required:
            trust_agent = "true" if trust_agent else "false"
        else:
            trust_agent = ""

        login_response = self._post(self.post_url,
                                    data={"username": self._username,
                                          "password": self._password,
                                          "execution": self.execution_input,
                                          "_eventId": "submit",
                                          "submit1": "Login1",
                                          "fpVisitorId": self.fp_visitor_id,
                                          "captcha": self._jcaptcha,
                                          "currentMenu": "1",
                                          "failN": str(self.fail_count),
                                          "mfaState": mfa_state,
                                          "geolocation": "",
                                          "trustAgent": trust_agent}, allow_redirects=True)

        return self._process_login_response(login_response)

    def _process_login_response(self, login_response: requests.Response) -> Tuple[LoginState, Union[
        MFAContext, object, None]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        message = extract_alert_message(login_response.text)

        if login_response.status_code == 401:
            #
            #
            error_message = message['title'] if message else '\u767b\u5f55\u5931\u8d25\uff0c\u7528\u6237\u540d\u6216\u5bc6\u7801\u9519\u8bef\u3002'
            self.fail_count += 1
            return LoginState.FAIL, error_message

        login_response.raise_for_status()
        if message:
            self.fail_count += 1
            return LoginState.FAIL, f"\u767b\u5f55\u5931\u8d25: {message['title']}"

        if is_safety_verify_page(login_response.text):
            return self._require_safety_verify_mfa(login_response)

        self.fail_count = 0
        self.has_login = True

        account_choices = extract_account_choices(login_response.text)
        if account_choices:
            self._choose_account_response = login_response
            #
            self.has_login = False
            return LoginState.REQUIRE_ACCOUNT_CHOICE, account_choices

        self.postLogin(login_response)
        return LoginState.SUCCESS, self.session

    def _require_safety_verify_mfa(self, safety_response: requests.Response) -> Tuple[LoginState, Union[
        MFAContext, object, None]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        sec_state = extract_input_value(safety_response.text, "secState")
        if sec_state is None:
            raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u4e8c\u6b21\u8ba4\u8bc1\u9875\u9762\uff0c\u4f46\u9875\u9762\u4e2d\u6ca1\u6709 secState \u5b57\u6bb5\u3002')
        self.fail_count = 0
        self.has_login = False
        self._safety_verify_response = safety_response
        self._safety_verify_mfa_requested = True
        self.mfa_context = self.MFAContext(
            self,
            sec_state,
            required=True,
            flow=self.MFAFlow.SAFETY_VERIFY,
        )
        return LoginState.REQUIRE_MFA, self.mfa_context

    def _finish_safety_verify(self) -> Tuple[LoginState, Union[MFAContext, object, None]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._safety_verify_response is None:
            raise RuntimeError('\u5f53\u524d\u4e0d\u9700\u8981\u5b8c\u6210 Safety Verify \u4e8c\u6b21\u8ba4\u8bc1\u3002')

        safety_response = self._safety_verify_response
        sec_state = extract_input_value(safety_response.text, "secState")
        execution = extract_execution_value(safety_response.text)
        event_id = extract_input_value(safety_response.text, "_eventId") or "submit"
        submit = extract_input_value(safety_response.text, "submit") or "Login1"

        if sec_state is None or execution is None:
            raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u7684\u4e8c\u6b21\u8ba4\u8bc1\u9875\u9762\u7f3a\u5c11\u5fc5\u8981\u7684\u9690\u85cf\u8868\u5355\u5b57\u6bb5\u3002')

        verify_response = self._post(
            safety_response.url,
            data={
                "secState": sec_state,
                "execution": execution,
                "_eventId": event_id,
                "geolocation": "",
                "fpVisitorId": self.fp_visitor_id,
                "submit": submit,
            },
            allow_redirects=True,
        )

        self._safety_verify_response = None
        self._safety_verify_mfa_requested = False
        return self._process_login_response(verify_response)

    def _finish_account_choice(self, account_type: AccountType, trust_agent=True):
        if not self._choose_account_response:
            raise RuntimeError('\u5f53\u524d\u4e0d\u9700\u8981\u9009\u62e9\u8d26\u6237\u3002')

        account_choices = extract_account_choices(self._choose_account_response.text)
        if account_choices is None:
            raise RuntimeError('\u5f53\u524d\u4e0d\u9700\u8981\u9009\u62e9\u8d26\u6237\u3002')

        selected_label = None
        if account_type == self.UNDERGRADUATE:
            for choice in account_choices:
                if '\u672c\u79d1' in choice['name']:
                    selected_label = choice['label']
                    break
        else:  # POSTGRADUATE
            for choice in account_choices:
                if '\u7814\u7a76' in choice['name']:
                    selected_label = choice['label']
                    break

        if not selected_label:
            raise ValueError('\u672a\u627e\u5230\u5339\u914d\u7684\u8d26\u6237\u7c7b\u578b\u6216\u672a\u63d0\u4f9b\u8d26\u6237\u7c7b\u578b\u3002')
        
        if self.mfa_context is not None and self.mfa_context.required:
            trust_agent = "true" if trust_agent else "false"
        else:
            trust_agent = ""

        choice_response = self._post("https://login.xjtu.edu.cn/cas/login",
                                     data={"execution": extract_execution_value(self._choose_account_response.text),
                                           "_eventId": "submit",
                                           "geolocation": "",
                                           "fpVisitorId": self.fp_visitor_id,
                                           "trustAgent": trust_agent,
                                           "username": selected_label,
                                           "useDefault": "false"},
                                     allow_redirects=True)
        choice_response.raise_for_status()

        self._choose_account_response = None
        self.has_login = True
        self.postLogin(choice_response)
        return LoginState.SUCCESS, self.session

    def postLogin(self, login_response) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    def encrypt_password(self, password: str, public_key=None) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if public_key is None:
            if self.rsa_public_key is None:
                self.rsa_public_key = self._get("https://login.xjtu.edu.cn/cas/jwt/publicKey",
                                                headers={"Referer": self.post_url}).text
            public_key = self.rsa_public_key

        #
        public_key_obj = RSA.import_key(public_key.encode())
        cipher = PKCS1_v1_5.new(public_key_obj)

        #
        encrypted_password = cipher.encrypt(password.encode())

        #
        encrypted_password_base64 = base64.b64encode(encrypted_password).decode()

        #
        encoded_password = "__RSA__" + encrypted_password_base64
        return encoded_password

    def _get(self, url, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.session.get(url, **kwargs)

    def _post(self, url, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.session.post(url, **kwargs)

    def login_or_raise(self, username: Optional[str] = None, password: Optional[str] = None, jcaptcha: str = "",
                       account_type: AccountType = POSTGRADUATE):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        state, info = self.login(username, password, jcaptcha, account_type)

        if state == LoginState.SUCCESS:
            return info
        elif state == LoginState.FAIL:
            raise ServerError(100, f"\u767b\u5f55\u5931\u8d25: {info}")
        elif state == LoginState.REQUIRE_CAPTCHA:
            raise ServerError(101, '\u767b\u5f55\u9700\u8981\u9a8c\u8bc1\u7801\u3002')
        elif state == LoginState.REQUIRE_MFA:
            raise ServerError(102, '\u767b\u5f55\u9700\u8981 MFA \u9a8c\u8bc1\u3002')
        elif state == LoginState.REQUIRE_ACCOUNT_CHOICE:
            raise ServerError(103, '\u767b\u5f55\u9700\u8981\u9009\u62e9\u8d26\u6237\u3002')
        else:
            raise ServerError(500, '\u672a\u77e5\u7684\u767b\u5f55\u72b6\u6001\u3002')


class NewWebVPNLogin(NewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def _get(self, url, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not url.startswith("https://webvpn.xjtu.edu.cn"):
            encrypted = getVPNUrl(url)
        else:
            encrypted = url
        a = self.session.get(encrypted, **kwargs)
        return a

    def _post(self, url, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not url.startswith("https://webvpn.xjtu.edu.cn"):
            encrypted = getVPNUrl(url)
        else:
            encrypted = url
        return self.session.post(encrypted, **kwargs)
