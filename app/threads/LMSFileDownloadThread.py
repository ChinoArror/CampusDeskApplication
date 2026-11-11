import json
import os

from ..components.ProgressInfoBar import ProgressBarThread


class _DownloadCanceledError(Exception):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class LMSFileDownloadThread(ProgressBarThread):
    def __init__(self, session, url: str, output_path: str, file_label: str, parent=None):
        super().__init__(parent)
        self.session = session
        self.url = url
        self.output_path = output_path
        self.file_label = file_label

    def _remove_partial_file(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.output_path:
            return
        if not os.path.exists(self.output_path):
            return
        try:
            os.remove(self.output_path)
        except OSError:
            pass

    def run(self):
        response = None
        try:
            #
            if not self.output_path or not self.output_path.strip():
                raise ValueError(self.tr('\u4e0b\u8f7d\u8def\u5f84\u4e3a\u7a7a'))
            if not os.path.isabs(self.output_path):
                raise ValueError(self.tr('\u4e0b\u8f7d\u8def\u5f84\u4e0d\u662f\u7edd\u5bf9\u8def\u5f84: {0}').format(self.output_path))

            self.titleChanged.emit(self.tr('\u6b63\u5728\u4e0b\u8f7d\u9644\u4ef6'))
            self.messageChanged.emit(self.tr('\u51c6\u5907\u4e0b\u8f7d\uff1a{0}').format(self.file_label))
            self.maximumChanged.emit(100)
            self.progressChanged.emit(0)

            response = self.session.get(self.url, stream=True, timeout=60)
            response.raise_for_status()
            total_raw = response.headers.get("Content-Length")
            total = int(total_raw) if total_raw and str(total_raw).isdigit() else None
            downloaded = 0

            if total is None or total <= 0:
                self.progressPaused.emit(True)
            else:
                self.progressPaused.emit(False)

            with open(self.output_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if not self.can_run:
                        raise _DownloadCanceledError()
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)

                    from ..LMSInterface import LMSInterface

                    if total and total > 0:
                        progress = int(downloaded * 100 / total)
                        self.progressChanged.emit(min(progress, 100))
                        self.messageChanged.emit(
                            self.tr("{0} / {1}").format(
                                LMSInterface.format_size(downloaded),
                                LMSInterface.format_size(total)
                            )
                        )
                    else:
                        self.messageChanged.emit(self.tr('\u5df2\u4e0b\u8f7d {0}').format(LMSInterface.format_size(downloaded)))

            self.progressChanged.emit(100)
            self.messageChanged.emit(self.tr('\u4e0b\u8f7d\u5b8c\u6210'))
            self.hasFinished.emit()
        except _DownloadCanceledError:
            self._remove_partial_file()
            self.canceled.emit()
        except Exception as e:
            self._remove_partial_file()
            msg = str(e)
            if hasattr(e, "response") and e.response is not None:
                try:
                    body = e.response.json()
                    json_msg = body.get("msg", "") if isinstance(body, dict) else ""
                    if json_msg:
                        msg = json_msg
                except Exception:
                    pass
            self.error.emit(self.tr('\u4e0b\u8f7d\u5931\u8d25'), msg)
            self.canceled.emit()
        finally:
            if response is not None:
                response.close()
