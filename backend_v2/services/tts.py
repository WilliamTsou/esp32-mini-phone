"""
實作層 · TTS（文字轉語音）— 微軟 edge-tts 免費神經語音。

對外露出兩個：
  - text_to_speech(text):    同步版（給 /speak、/voice 用）。裡面開執行緒跑自己的事件迴圈。
  - synthesize_async(text):  非同步版（給 V2.1 /voice_stream 用）。直接 await，不用開執行緒。

為什麼有兩版：
  edge-tts 本身是「非同步」的。在同步函式裡要用它，得開一條新執行緒繞過去（麻煩）；
  但在 async 端點裡，我們可以直接 await 它，乾淨很多。所以串流版用 synthesize_async。
換 TTS 只改這個檔。
"""

import os
import asyncio
import tempfile
import threading

import edge_tts

import config


def text_to_speech(text: str) -> bytes:
    """
    同步版：把文字唸成 mp3，回傳 mp3 位元組。
    edge-tts 是非同步的，而這裡是同步函式、又跑在 FastAPI 的事件迴圈裡，
    直接 asyncio.run() 會打架，所以開一條新執行緒、在裡面跑自己的迴圈。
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


async def synthesize_async(text: str) -> bytes:
    """
    非同步版：在 async 環境裡直接 await edge-tts，收集 mp3 位元組回傳。
    不用開執行緒、不用暫存檔——因為我們人就在事件迴圈裡，可以乖乖 await。
    """
    communicate = edge_tts.Communicate(text, config.TTS_VOICE)
    buf = bytearray()
    async for chunk in communicate.stream():   # edge-tts 一小塊一小塊吐音訊
        if chunk["type"] == "audio":
            buf.extend(chunk["data"])
    return bytes(buf)
