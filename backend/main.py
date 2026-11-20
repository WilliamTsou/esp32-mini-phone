"""
ESP32 語音助理 — 後端（Claude 問答 + 本機語音版）

端點：
  GET  /        健康檢查
  POST /ask     收文字 → 問 Claude → 回文字
  POST /speak   收文字 → 本機轉語音 → 回聲音
  POST /voice   收錄音 → Whisper 聽懂 → 問 Claude → 轉語音 → 回聲音（完整一條龍）

這一版完全離開 Gemini：
  - 問答用 Claude（你的 ANTHROPIC_API_KEY），付多少用多少，不會每日歸零。
  - 語音用 edge-tts（微軟免費神經語音），自然、免費、免金鑰（要連網）。輸出 mp3。

M0 量測：每次 /voice 都記錄 STT / LLM / TTS 各花多久 → metrics.csv。

跑起來（在 backend/，先 conda activate esp32）：
    1. pip install -r requirements.txt
    2. .env 裡放 ANTHROPIC_API_KEY=你的金鑰
    3. uvicorn main:app --reload
打開 http://127.0.0.1:8000/docs 測試。
"""

import os
import csv
import time
import asyncio
import datetime
import tempfile
import threading

import anthropic
import edge_tts
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import StreamingResponse
from faster_whisper import WhisperModel
from pydantic import BaseModel

# AI 忙線／限流、重試用完還是失敗時，統一給使用者看／聽到的這句話
BUSY_MESSAGE = "抱歉，AI 現在忙線中，請稍後再試一次。"

# 給 AI 的「人設」：控制語氣和長度。答案短 → LLM 和 TTS 都快。
SYSTEM_PROMPT = """你是一台小手機裡的語音助理。
- 回答非常簡短，最多兩三句話，因為答案會被唸出來給使用者聽。
- 直接講重點，不要列清單、不要長篇大論。
- 用繁體中文、口語、親切的語氣。"""

# 用哪個 Claude 模型。Haiku 最快最便宜，很適合語音助理。
# 若報「model 不存在」，去 console.anthropic.com 查最新型號改這裡。
CLAUDE_MODEL = "claude-haiku-5-5"

# edge-tts 的聲音。zh-TW-HsiaoChenNeural = 台灣中文女聲。
# 換男聲：zh-TW-YunJheNeural；大陸腔：zh-CN-XiaoxiaoNeural。
TTS_VOICE = "zh-TW-HsiaoChenNeural"

# 聲音存放資料夾
AUDIO_IN_DIR = "audio_in"
AUDIO_OUT_DIR = "audio_out"
os.makedirs(AUDIO_IN_DIR, exist_ok=True)
os.makedirs(AUDIO_OUT_DIR, exist_ok=True)

# M0：基準線記錄檔
METRICS_FILE = "metrics.csv"

# 讀取 .env 裡的金鑰（這一版只需要 ANTHROPIC_API_KEY）
load_dotenv()

# 建立 Claude 客戶端（自動讀環境變數 ANTHROPIC_API_KEY）
claude = anthropic.Anthropic()

# 載入 Whisper 語音辨識模型（第一次啟動會自動下載，約 150MB）
whisper = WhisperModel("base", device="cpu", compute_type="int8")

app = FastAPI(title="ESP32 語音助理後端")


# ---- 資料形狀 ----
class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str


# ---- 小工具 ----
def timestamp() -> str:
    """產生像 20261120_001530 的時間字串，當檔名用，避免互相覆蓋。"""
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def save_audio(folder: str, prefix: str, data: bytes, ext: str = "wav") -> str:
    """把一段聲音存進指定資料夾，回傳存檔路徑。"""
    path = os.path.join(folder, f"{prefix}_{timestamp()}.{ext}")
    with open(path, "wb") as f:
        f.write(data)
    return path


def record_metrics(row: dict) -> None:
    """把一次請求各階段耗時 append 到 metrics.csv，當作基準線。"""
    fields = ["time", "stt_s", "llm_s", "tts_s", "total_s", "heard_len", "answer_len"]
    file_exists = os.path.exists(METRICS_FILE)
    with open(METRICS_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


# ---- 問答：Claude（含忙線／限流自動重試）----
class AIBusyError(Exception):
    """Claude 忙線或限流、重試多次仍失敗時丟出。"""


def ask_ai(question: str, max_retries: int = 4) -> str:
    """
    把一段文字問題交給 Claude，回傳答案文字。
    遇到暫時性錯誤（限流、伺服器忙、連線失敗）就指數退避重試（1、2、4、8 秒）。
    """
    for attempt in range(max_retries):
        try:
            msg = claude.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=300,          # 限制長度，答案不會爆長
                system=SYSTEM_PROMPT,    # 人設規則：講短、口語
                messages=[{"role": "user", "content": question}],
            )
            # Claude 的回覆可能有好幾塊（思考塊、文字塊…）。
            # 不要賭「第 0 塊是文字」，而是把所有「文字塊」挑出來接起來。
            return "".join(
                block.text for block in msg.content if block.type == "text"
            ).strip()
        except (anthropic.RateLimitError,
                anthropic.InternalServerError,
                anthropic.APIConnectionError) as e:
            wait = 2 ** attempt          # 1, 2, 4, 8 秒
            print(f"[ai] 暫時性錯誤（第 {attempt + 1}/{max_retries} 次），{wait}s 後重試… {e}")
            if attempt < max_retries - 1:
                time.sleep(wait)
            else:
                raise AIBusyError() from e


# ---- 文字轉語音：edge-tts 免費神經語音（換 TTS 只改這個函式）----
def text_to_speech(text: str) -> bytes:
    """
    用微軟 edge-tts 的免費神經語音把文字唸成 mp3。自然、免費、免金鑰（要連網）。
    回傳的是 mp3 位元組。想換別的 TTS，只改這個函式。
    """
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
        out_path = tmp.name

    async def _gen():
        await edge_tts.Communicate(text, TTS_VOICE).save(out_path)

    # edge-tts 是「非同步」的，而這裡是同步函式、又跑在 FastAPI 的事件迴圈裡。
    # 直接 asyncio.run() 會跟既有迴圈打架，所以開一條新執行緒、在裡面跑自己的迴圈。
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


# ---- 一條龍核心：給一段錄音，回一段聲音 ----
def run_pipeline(audio_bytes: bytes, suffix: str = ".wav") -> tuple[bytes, str, str]:
    """
    錄音 → 聽懂 → 問 AI → 轉語音。回傳 (回覆聲音, 聽到的文字, 回答的文字)。
    每一段用 time.perf_counter() 計時（單調時鐘，專量時間差）。
    """
    save_audio(AUDIO_IN_DIR, "in", audio_bytes, suffix.lstrip("."))

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        # 1) STT：聲音轉文字
        t0 = time.perf_counter()
        segments, _ = whisper.transcribe(tmp_path)
        heard = "".join(seg.text for seg in segments).strip()
        t1 = time.perf_counter()

        # 2) LLM：問 Claude（忙線重試用完就改用「忙線中」那句話）
        if not heard:
            answer = "抱歉，我沒有聽清楚。"
        else:
            try:
                answer = ask_ai(heard)
            except AIBusyError:
                answer = BUSY_MESSAGE
        t2 = time.perf_counter()

        # 3) TTS：文字轉聲音
        reply_audio = text_to_speech(answer)
        t3 = time.perf_counter()
    finally:
        os.remove(tmp_path)

    save_audio(AUDIO_OUT_DIR, "out", reply_audio, ext="mp3")

    stt_s, llm_s, tts_s = t1 - t0, t2 - t1, t3 - t2
    total_s = t3 - t0
    print(f"[metrics] STT {stt_s:.2f}s | LLM {llm_s:.2f}s | TTS {tts_s:.2f}s | total {total_s:.2f}s")
    record_metrics({
        "time": timestamp(),
        "stt_s": round(stt_s, 3),
        "llm_s": round(llm_s, 3),
        "tts_s": round(tts_s, 3),
        "total_s": round(total_s, 3),
        "heard_len": len(heard),
        "answer_len": len(answer),
    })

    return reply_audio, heard, answer


# ---- 端點 ----
@app.get("/")
def health_check():
    return {"status": "ok", "message": "後端活著！"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """收文字 → 問 Claude → 回文字。忙線重試用完就回友善訊息。"""
    try:
        return AskResponse(answer=ask_ai(req.question))
    except AIBusyError:
        return AskResponse(answer=BUSY_MESSAGE)


@app.post("/speak")
def speak(req: AskRequest):
    """收文字 → 本機轉語音 → 回聲音。單獨測發聲用。"""
    audio = text_to_speech(req.question)
    save_audio(AUDIO_OUT_DIR, "speak", audio, ext="mp3")
    return StreamingResponse(io_bytes(audio), media_type="audio/mpeg")


@app.post("/voice")
async def voice(audio: UploadFile = File(...)):
    """完整一條龍：錄音 → 聽懂 → 問 AI → 轉語音 → 回聲音。"""
    suffix = os.path.splitext(audio.filename or "")[1] or ".wav"
    audio_bytes = await audio.read()
    reply_audio, _, _ = run_pipeline(audio_bytes, suffix)
    return StreamingResponse(io_bytes(reply_audio), media_type="audio/mpeg")


def io_bytes(data: bytes):
    """把一段位元組包成可串流的物件（給 StreamingResponse 用）。"""
    import io
    return io.BytesIO(data)
