"""
協調層 · Pipeline（一條龍）— 把 STT → LLM → TTS 串起來，並量測每段耗時。

這一層是「總指揮」：它自己不聽寫、不問 AI、不發音，只負責照順序呼叫各層，
並用碼錶（perf_counter）記下每一段花多久（M0 基準線）。
看一個檔就知道整條流程長怎樣——這是分層最大的好處。
"""

import os
import time
import tempfile

import config
import utils
import agent
from services import stt, tts, llm


def run_pipeline(audio_bytes: bytes, suffix: str = ".wav") -> tuple[bytes, str, str]:
    """
    錄音 → 聽懂 → 問 AI → 轉語音。回傳 (回覆聲音 mp3, 聽到的文字, 回答的文字)。
    每一段用 time.perf_counter() 計時（單調時鐘，專量時間差）。
    """
    utils.save_audio(config.AUDIO_IN_DIR, "in", audio_bytes, suffix.lstrip("."))

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        # 1) STT：聲音轉文字
        t0 = time.perf_counter()
        heard = stt.transcribe(tmp_path)
        t1 = time.perf_counter()

        # 2) LLM：問 Claude（忙線重試用完就改用「忙線中」那句話）
        if not heard:
            answer = "抱歉，我沒有聽清楚。"
        else:
            try:
                answer = agent.ask_ai(heard)
            except llm.AIBusyError:
                answer = config.BUSY_MESSAGE
        t2 = time.perf_counter()

        # 3) TTS：文字轉聲音
        reply_audio = tts.text_to_speech(answer)
        t3 = time.perf_counter()
    finally:
        os.remove(tmp_path)

    utils.save_audio(config.AUDIO_OUT_DIR, "out", reply_audio, ext="mp3")

    stt_s, llm_s, tts_s = t1 - t0, t2 - t1, t3 - t2
    total_s = t3 - t0
    print(f"[metrics] STT {stt_s:.2f}s | LLM {llm_s:.2f}s | TTS {tts_s:.2f}s | total {total_s:.2f}s")
    utils.record_metrics({
        "time": utils.timestamp(),
        "stt_s": round(stt_s, 3),
        "llm_s": round(llm_s, 3),
        "tts_s": round(tts_s, 3),
        "total_s": round(total_s, 3),
        "heard_len": len(heard),
        "answer_len": len(answer),
    })

    return reply_audio, heard, answer
