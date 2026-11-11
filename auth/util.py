import hashlib
import platform
import time
import uuid

import requests
from fake_useragent import UserAgent
from Crypto.Cipher import AES
from binascii import hexlify, unhexlify


def get_timestamp() -> int:
    return int(round(time.time() * 1000))


#
_ua = UserAgent(platforms=['desktop'])


def get_session(fit_system=False) -> requests.Session:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    session = requests.Session()
    if fit_system:
        ua_data = generate_user_agent()
    else:
        ua_data = _ua.random
    session.headers.update({"User-Agent": ua_data})
    return session


class ServerError(Exception):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message

    def __str__(self):
        return f"ServerError: {self.code} {self.message}"

    @classmethod
    def from_json(cls, json_data):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(json_data["code"], json_data["message"])


key_ = b'wrdvpnisthebest!'
iv_ = b'wrdvpnisthebest!'
institution = 'webvpn.xjtu.edu.cn'  # Change the hostname here like 'webvpn.xxx.edu.cn'


def getCiphertext(plaintext, key=key_, cfb_iv=iv_, size=128):
    """From plaintext hostname to ciphertext"""
    message = plaintext.encode('utf-8')

    cfb_cipher_encrypt = AES.new(key, AES.MODE_CFB, cfb_iv, segment_size=size)  # Must include segment_size
    mid = cfb_cipher_encrypt.encrypt(message)

    return hexlify(mid).decode()


def getPlaintext(ciphertext, key=key_, cfb_iv=iv_, size=128):
    """From ciphertext hostname to plaintext"""
    message = unhexlify(ciphertext.encode('utf-8'))

    cfb_cipher_decrypt = AES.new(key, AES.MODE_CFB, cfb_iv, segment_size=size)
    cfb_msg_decrypt = cfb_cipher_decrypt.decrypt(message).decode('utf-8')

    return cfb_msg_decrypt


def getVPNUrl(url):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    parts = url.split('://', maxsplit=1)
    pro = parts[0]
    add = parts[1]

    hosts = add.split('/')
    domain = hosts[0].split(':')[0]
    port = '-' + hosts[0].split(':')[1] if ":" in hosts[0] else ''
    cph = getCiphertext(domain)
    fold = '/'.join(hosts[1:])

    key = hexlify(iv_).decode('utf-8')

    return 'https://' + institution + '/' + pro + port + '/' + key + cph + '/' + fold


def getOrdinaryUrl(url):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    parts = url.split('/')
    pro = parts[3]
    key_cph = parts[4]

    if '-' in pro:
        pro, port = pro.split('-')
    else:
        port = ''

    if key_cph[:16] == hexlify(iv_).decode('utf-8'):
        print(key_cph[:32])
        return None
    else:
        hostname = getPlaintext(key_cph[32:])
        fold = '/'.join(parts[5:])
        if port:
            hostname += ':' + port
        return pro + "://" + hostname + '/' + fold


def _visitor_id_hash():
    #
    system_info = {
        'platform': platform.platform(),
        'machine': platform.machine(),
        'processor': platform.processor(),
        'python_version': platform.python_version(),
        'mac_address': ':'.join(['{:02x}'.format((uuid.getnode() >> ele) & 0xff) for ele in range(0, 8 * 6, 8)][::-1])
    }

    #
    fingerprint_string = '|'.join([f"{k}:{v}" for k, v in sorted(system_info.items())])

    #
    hash_object = hashlib.sha256(fingerprint_string.encode())
    fingerprint_hash = hash_object.hexdigest()

    return fingerprint_hash


def old_fp_visitor_id():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return _visitor_id_hash()[:16]


def generate_fp_visitor_id():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return _visitor_id_hash()[:32]


def generate_random_visitor_id():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return uuid.uuid4().hex


def generate_user_agent() -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    os_name = platform.system()
    if not os_name:
        return _ua.random
    elif os_name == 'Darwin':
        os_name = "Mac OS X"

    return UserAgent(os=[os_name], browsers=['Chrome', 'Firefox', 'Edge']).random






