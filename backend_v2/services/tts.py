"""
實作層 · TTS（Text-to-Speech，文字轉語音）— 目前用微軟 edge-tts 免費神經語音。

對外只露出一個名字：text_to_speech(文字) -> mp3 位元組。
上層只認得這個名字，不管裡面是 edge-tts 還是別的。換 TTS 只改這個檔。
"""

import os
import asyncio
import tempfile
import threading

import edge_tts

import config


def text_to_speech(text: str) -> bytes:
    """
    把文字唸成 mp3，回傳 mp3 位元組。自然、免費、免金鑰（要連網）。

    小眉角：edge-tts 是「非同步」的，而這裡是同步函式、又跑在 FastAPI 的事件迴圈裡。
    直接 asyncio.run() 會跟既有的事件迴圈打架，所以開一條新執行緒、在裡面跑自己的迴圈。
    """
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
        out_path = tmp.name

    async def _gen():
        await edge_tts.Communicate(text, config.TTS_VOICE).save(out_path)

    def worker():
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_gen())
        finally:
            loop.close()

    t = threading.Thread(target=worker)
    t.start()
    t.join()

    try:
        with open(out_path, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)
