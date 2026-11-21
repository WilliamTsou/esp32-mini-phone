"""
共用小工具 — 跨層都會用到的雜事（存檔、計時字串、寫 metrics、包串流）。

這些不屬於任何特定一層（STT/LLM/TTS 都可能用），所以單獨抽出來，誰要誰 import。
只依賴 config（最底層），不依賴任何 service / 邏輯層。
"""

import io
import os
import csv
import datetime

import config


def timestamp() -> str:
    """產生像 20261121_001530 的時間字串，當檔名用，避免互相覆蓋。"""
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def save_audio(folder: str, prefix: str, data: bytes, ext: str = "wav") -> str:
    """把一段聲音存進指定資料夾，回傳存檔路徑。"""
    path = os.path.join(folder, f"{prefix}_{timestamp()}.{ext}")
    with open(path, "wb") as f:
        f.write(data)
    return path


def record_metrics(row: dict) -> None:
    """把一次請求各階段耗時 append 到 metrics.csv，當作基準線（M0）。"""
    fields = ["time", "stt_s", "llm_s", "tts_s", "total_s", "heard_len", "answer_len"]
    file_exists = os.path.exists(config.METRICS_FILE)
    with open(config.METRICS_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def io_bytes(data: bytes) -> io.BytesIO:
    """把一段位元組包成可串流的物件（給 FastAPI 的 StreamingResponse 用）。"""
    return io.BytesIO(data)
