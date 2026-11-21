"""
實作層 · STT（Speech-to-Text，聲音轉文字）— 目前用 faster-whisper。

對外只露出一個名字：transcribe(音檔路徑) -> 文字。
上層（pipeline）只認得這個名字，不管裡面是 Whisper 還是別的。
哪天要換成別的聽寫引擎，只改這一個檔，pipeline 一行都不用動。
"""

from faster_whisper import WhisperModel

import config

# 載入 Whisper 模型（第一次啟動會自動下載，約 150MB）。
# device="cpu"、compute_type="int8" = 用 CPU、壓成 8-bit，省記憶體也夠快。
_whisper = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")


def transcribe(audio_path: str) -> str:
    """把一個音檔聽寫成文字。聽不到東西就回空字串。"""
    segments, _ = _whisper.transcribe(audio_path)
    return "".join(seg.text for seg in segments).strip()
