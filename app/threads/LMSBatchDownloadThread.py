import json
import logging
import os
import re
import threading
from collections import deque

from PyQt5.QtCore import pyqtSignal, QThread

from ..components.ProgressInfoBar import ProgressBarThread
from ..sub_interfaces.lms.common import format_size as common_format_size, format_replay_video_label
from ..utils import cfg
from lms import LMSUtil
from lms.models import ActivityType


logger = logging.getLogger("default")


class _DownloadJob:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, url: str, output_path: str, file_label: str, session):
        self.url = url
        self.output_path = output_path
        self.file_label = file_label
        self.session = session


class LMSBatchDownloadThread(ProgressBarThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    fileStarted = pyqtSignal(str)
    fileCompleted = pyqtSignal(str, bool, str)
    allCompleted = pyqtSignal(int, int)

    @staticmethod
    def max_concurrent() -> int:
        return max(1, min(6, cfg.lmsBatchDownloadConcurrency.value))

    def __init__(self, selected_activities, activity_type, account,
                 target_dir, layout_mode,
                 download_uploads=True, download_submissions=True, download_marked=False,
                 parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self._selected_activities = [dict(a) for a in selected_activities if isinstance(a, dict)]
        self._activity_type = activity_type
        self._account = account
        self._target_dir = target_dir
        self._layout_mode = layout_mode
        self._download_uploads = download_uploads
        self._download_submissions = download_submissions
        self._download_marked = download_marked

        self._session = None
        self._util = None
        self._jobs: deque[_DownloadJob] = deque()
        self._active_workers: list[_WorkerThread] = []
        self._lock = threading.Lock()
        self._success_count = 0
        self._fail_count = 0
        self._total_jobs = 0
        self._completed_jobs = 0

    def _ensure_login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.titleChanged.emit(self.tr('\u6279\u91cf\u4e0b\u8f7d'))
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u601d\u6e90\u5b66\u5802\u2026'))

        if self._account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            return False

        try:
            session = self._account.session_manager.get_session("lms")
            session.ensure_login(
                self._account.username,
                self._account.password,
                account=self._account,
                mfa_provider=self._account.session_manager.mfa_provider,
                allow_qrcode_login=False,
            )
        except Exception as e:
            self.error.emit(self.tr('\u767b\u5f55\u5931\u8d25'), str(e))
            return False

        self._session = session
        self._util = LMSUtil(session)
        return True

    def run(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self._ensure_login():
            self.canceled.emit()
            return

        #
        files = self._collect_all()
        if not self.can_run:
            self.canceled.emit()
            return
        if not files:
            self.messageChanged.emit(self.tr('\u6ca1\u6709\u627e\u5230\u53ef\u4e0b\u8f7d\u7684\u6587\u4ef6'))
            self.allCompleted.emit(0, 0)
            self.hasFinished.emit()
            return

        #
        self._download_all(files)

    #

    def _collect_all(self) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        total = len(self._selected_activities)
        files: list = []

        for idx, activity in enumerate(self._selected_activities, start=1):
            if not self.can_run:
                return files

            activity_id = activity.get("id")
            if not isinstance(activity_id, int):
                continue
            activity_title = str(activity.get("title") or "-")
            safe_title = self._sanitize_filename(activity_title)
            act_type = str(activity.get("type") or "")

            self.messageChanged.emit(
                self.tr('\u6b63\u5728\u83b7\u53d6\u6d3b\u52a8\u8be6\u60c5 ({0}/{1})\uff1a{2}').format(idx, total, activity_title)
            )
            self.progressChanged.emit(int(idx * 50 / total))

            try:
                detail = self._util.get_activity_detail(activity_id)
            except Exception as e:
                logger.exception('\u83b7\u53d6\u6d3b\u52a8\u8be6\u60c5\u5931\u8d25 activity_id=%s', activity_id)
                self.messageChanged.emit(self.tr('\u8df3\u8fc7\u300c{0}\u300d\uff1a{1}').format(activity_title, str(e)))
                continue
            if not isinstance(detail, dict):
                continue

            if act_type == ActivityType.HOMEWORK.value:
                if self._download_uploads:
                    self._collect_uploads(files, detail, safe_title, activity_title)
                if self._download_submissions:
                    self._collect_submission_uploads(files, detail, safe_title, activity_title)
                if self._download_marked:
                    self._collect_marked_attachments(files, detail, safe_title, activity_title, self._util)
            elif act_type == ActivityType.MATERIAL.value:
                self._collect_uploads(files, detail, safe_title, activity_title)
            elif act_type == ActivityType.LESSON.value:
                self._collect_replay_videos(files, detail, safe_title, activity_title)

        return files

    @staticmethod
    def _sanitize_filename(name: str) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cleaned = re.sub(r'[\\/:*?"<>|]+', "_", name)
        cleaned = cleaned.strip().strip(".")
        return cleaned or "file"

    def _output_path(self, file_name: str, safe_activity_title: str) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        safe = self._sanitize_filename(file_name)
        if self._layout_mode == "hierarchical":
            sub = os.path.join(self._target_dir, safe_activity_title)
            os.makedirs(sub, exist_ok=True)
            return os.path.join(sub, safe)
        return os.path.join(self._target_dir, safe)

    @staticmethod
    def _collect_uploads(files, detail, safe_title, activity_title):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for upload in (detail.get("uploads") or []):
            if not isinstance(upload, dict):
                continue
            url = upload.get("download_url") or upload.get("preview_url")
            if not isinstance(url, str) or not url:
                continue
            name = str(upload.get("name") or "file")
            files.append((url, name, f"{activity_title}_{name}", safe_title))

    @staticmethod
    def _collect_submission_uploads(files, detail, safe_title, activity_title):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        sl = detail.get("submission_list")
        if not isinstance(sl, dict):
            return
        all_u: list[dict] = []
        up = sl.get("uploads")
        if isinstance(up, list):
            all_u.extend(u for u in up if isinstance(u, dict))
        items = sl.get("list")
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                iu = item.get("uploads")
                if isinstance(iu, list):
                    all_u.extend(u for u in iu if isinstance(u, dict))
        for u in all_u:
            url = u.get("download_url") or u.get("preview_url")
            if not isinstance(url, str) or not url:
                continue
            name = str(u.get("name") or "file")
            files.append((url, f"\u63d0\u4ea4_{name}", f"{activity_title}_\u63d0\u4ea4_{name}", safe_title))

    @staticmethod
    def _collect_marked_attachments(files, detail, safe_title, activity_title, util):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        sl = detail.get("submission_list")
        if not isinstance(sl, dict):
            return
        items = sl.get("list")
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            sid = item.get("id")
            if not isinstance(sid, int):
                continue
            try:
                md = util.get_submission_marked_attachments(sid)
            except Exception:
                continue
            if not isinstance(md, dict):
                continue
            for rule in (md.get("rules") or []):
                if not isinstance(rule, dict):
                    continue
                url = rule.get("url") or rule.get("marked_attachment_url")
                if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                    continue
                on = rule.get("origin_upload_name") or '\u6279\u9605\u6587\u4ef6'
                so = LMSBatchDownloadThread._sanitize_filename(str(on))
                fn = (so.rsplit(".", 1)[0] + '_\u6279\u9605.' + so.rsplit(".", 1)[1]
                      if "." in so and not so.endswith(".") else so + '_\u6279\u9605')
                files.append((url, f"\u6279\u9605_{fn}", f"{activity_title}_\u6279\u9605_{fn}", safe_title))

    @staticmethod
    def _collect_replay_videos(files, detail, safe_title, activity_title):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for v in (detail.get("replay_videos") or []):
            if not isinstance(v, dict):
                continue
            url = v.get("download_url") or v.get("play_url")
            if not isinstance(url, str) or not url:
                continue
            label = format_replay_video_label(v.get("label"))
            fn = f"{label}_{common_format_size(v.get('size', 0))}.mp4"
            files.append((url, fn, f"{activity_title}_{label}", safe_title))

    #

    def _download_all(self, files: list):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._total_jobs = len(files)
        self._success_count = self._fail_count = self._completed_jobs = 0

        self.titleChanged.emit(self.tr('\u6b63\u5728\u4e0b\u8f7d'))
        self.messageChanged.emit(self.tr('0 / {0} \u5df2\u5b8c\u6210').format(self._total_jobs))
        self.maximumChanged.emit(self._total_jobs)
        self.progressChanged.emit(0)

        for url, fn, label, safe_title in files:
            self._jobs.append(_DownloadJob(url, self._output_path(fn, safe_title), label, self._session))

        while self._jobs and self.can_run:
            with self._lock:
                while len(self._active_workers) < self.max_concurrent() and self._jobs and self.can_run:
                    job = self._jobs.popleft()
                    w = _WorkerThread(job)
                    w.finished.connect(self._onWorkerFinished)
                    self._active_workers.append(w)
                    w.start()
                    self.fileStarted.emit(job.file_label)
            self.msleep(100)

        with self._lock:
            rem = list(self._active_workers)
        for w in rem:
            w.wait()
        with self._lock:
            self._active_workers.clear()

        if not self.can_run:
            self.canceled.emit()
            return

        self.progressChanged.emit(self._total_jobs)
        self.messageChanged.emit(self.tr('{0} / {1} \u5df2\u5b8c\u6210').format(self._total_jobs, self._total_jobs))
        self.allCompleted.emit(self._success_count, self._fail_count)
        self.hasFinished.emit()

    def _onWorkerFinished(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        w = self.sender()
        if w is None:
            return
        with self._lock:
            self._completed_jobs += 1
            if w.success:
                self._success_count += 1
            else:
                self._fail_count += 1
            n = self._completed_jobs
            if w in self._active_workers:
                self._active_workers.remove(w)
        self.progressChanged.emit(n)
        self.messageChanged.emit(self.tr('{0} / {1} \u5df2\u5b8c\u6210').format(n, self._total_jobs))
        self.fileCompleted.emit(w.job.file_label, w.success, w.error_msg)

    def onStopSignal(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._lock:
            workers = list(self._active_workers)
        for w in workers:
            w.stop()

    @staticmethod
    def _extract_error_msg(e: Exception) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        if hasattr(e, "response") and e.response is not None:
            try:
                body = e.response.json()
                msg = body.get("msg", "") if isinstance(body, dict) else ""
                if msg:
                    return msg
            except Exception:
                pass
        return str(e)


class _WorkerThread(QThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, job: _DownloadJob, parent=None):
        super().__init__(parent)
        self.job = job
        self.success = False
        self.error_msg = ""
        self._can_run = True

    def stop(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._can_run = False

    def run(self):
        resp = None
        try:
            #
            if not self.job.output_path or not self.job.output_path.strip():
                raise ValueError(self.tr('\u4e0b\u8f7d\u8def\u5f84\u4e3a\u7a7a'))
            if not os.path.isabs(self.job.output_path):
                raise ValueError(self.tr('\u4e0b\u8f7d\u8def\u5f84\u4e0d\u662f\u7edd\u5bf9\u8def\u5f84: {0}').format(self.job.output_path))

            resp = self.job.session.get(self.job.url, stream=True, timeout=60)
            resp.raise_for_status()
            os.makedirs(os.path.dirname(self.job.output_path), exist_ok=True)
            with open(self.job.output_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    if not self._can_run:
                        self._cleanup()
                        self.success = False
                        self.error_msg = self.tr('\u5df2\u53d6\u6d88')
                        return
                    if not chunk:
                        continue
                    f.write(chunk)
            self.success = True
        except Exception as e:
            logger.exception('\u4e0b\u8f7d\u5931\u8d25: %s -> %s', self.job.url, self.job.output_path)
            self._cleanup()
            self.success = False
            self.error_msg = LMSBatchDownloadThread._extract_error_msg(e)
        finally:
            if resp is not None:
                resp.close()

    def _cleanup(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.job.output_path and os.path.exists(self.job.output_path):
            try:
                os.remove(self.job.output_path)
            except OSError:
                pass
