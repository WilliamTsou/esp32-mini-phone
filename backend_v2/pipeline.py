"""
協調層 · Pipeline（一條龍）— 把 STT → LLM → TTS 串起來，並量測耗時。

兩個版本：
  - run_pipeline(...):         一次講完版（給 /voice）。回傳 (整段聲音, 聽到的字, 回答的字)。
  - run_pipeline_stream(...):  串流版（給 /voice_stream）。是 async 產生器，逐段吐出聲音，
                               並量測「第一次出聲」要多久（V2.1 最在乎的數字）。
"""

import os
import csv
import time
import asyncio
import tempfile

import config
import utils
import agent
from services import stt, tts, llm


def run_pipeline(audio_bytes: bytes, suffix: str = ".wav") -> tuple[bytes, str, str]:
    """一次講完版：錄音 → 聽懂 → 問 AI → 轉語音。回傳 (回覆聲音 mp3, 聽到的字, 回答的字)。"""
    utils.save_audio(config.AUDIO_IN_DIR, "in", audio_bytes, suffix.lstrip("."))

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        t0 = time.perf_counter()
        heard = stt.transcribe(tmp_path)
        t1 = time.perf_counter()

        if not heard:
            answer = "抱歉，我沒有聽清楚。"
        else:
            try:
                answer = agent.ask_ai(heard)
            except llm.AIBusyError:
                answer = config.BUSY_MESSAGE
        t2 = time.perf_counter()

        reply_audio = tts.text_to_speech(answer)
        t3 = time.perf_counter()
    finally:
        os.remove(tmp_path)

    utils.save_audio(config.AUDIO_OUT_DIR, "out", reply_audio, ext="mp3")
    print(f"[metrics] STT {t1-t0:.2f}s | LLM {t2-t1:.2f}s | TTS {t3-t2:.2f}s | total {t3-t0:.2f}s")
    return reply_audio, heard, answer


async def run_pipeline_stream(audio_bytes: bytes, suffix: str = ".wav"):
    """
    串流版：錄音 → 聽懂 →（邊生成邊逐句合成）→ 逐段 yield 聲音。
    STT 不能串流（錄音要整段上傳完才能聽寫），所以先做完 STT，
    再對「問 AI + 合成」開串流。順便量「第一次出聲」要多久。
    """
    utils.save_audio(config.AUDIO_IN_DIR, "in", audio_bytes, suffix.lstrip("."))

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    chunks: list[bytes] = []
    first_audio_t = None
    t0 = time.perf_counter()
    t1 = t0
    try:
        # STT 是同步、會卡住的工作，丟到背景執行緒跑，才不會卡住事件迴圈。
        heard = await asyncio.to_thread(stt.transcribe, tmp_path)
        t1 = time.perf_counter()

        if not heard:
            yield await tts.synthesize_async("抱歉，我沒有聽清楚。")
            return

        # 核心：agent.stream_ai 逐句吐語音，我們收到一段就 yield 一段。
        async for audio in agent.stream_ai(heard):
            if first_audio_t is None:
                first_audio_t = time.perf_counter()   # 記下「第一次出聲」的時刻
            chunks.append(audio)
            yield audio
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    t_end = time.perf_counter()
    if chunks:
        utils.save_audio(config.AUDIO_OUT_DIR, "out_stream", b"".join(chunks), ext="mp3")
    ttfs = (first_audio_t - t0) if first_audio_t else (t_end - t0)
    print(f"[metrics-stream] STT {t1-t0:.2f}s | 第一次出聲 {ttfs:.2f}s | 全部講完 {t_end-t0:.2f}s")
    _record_stream_metrics(t1 - t0, ttfs, t_end - t0, len(heard))


def _record_stream_metrics(stt_s: float, first_audio_s: float, total_s: float, heard_len: int) -> None:
    """把串流版的關鍵數字（尤其是『第一次出聲』）記到 metrics_stream.csv。"""
    path = "metrics_stream.csv"
    fields = ["time", "stt_s", "first_audio_s", "total_s", "heard_len"]
    exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if not exists:
            w.writeheader()
        w.writerow({
            "time": utils.timestamp(),
            "stt_s": round(stt_s, 3),
            "first_audio_s": round(first_audio_s, 3),
            "total_s": round(total_s, 3),
            "heard_len": heard_len,
        })
