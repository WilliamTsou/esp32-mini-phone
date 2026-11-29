"""
串流版延遲量測 — 比「第一次收到聲音」要多久（V2.1 最在乎的數字）。

跟 benchmark.py 的差別：
  benchmark.py 打 /voice（一次講完），只能量「整包回來」要多久。
  這支打 /voice_stream，量「第一個位元組（第一聲）」什麼時候到 —— 這才是使用者的體感。

用法（後端要先跑著，在 backend_v2/）：
    python tests/bench_stream.py tests/audio/test-time-weather-zh.m4a

對照組：同一個音檔也跑 benchmark.py 看 /voice 的總時間，兩個數字一比，就知道串流省了多少等待。
"""

import sys
import time
import urllib.request

URL = "http://127.0.0.1:8000/voice_stream"


def run(wav_path: str) -> None:
    with open(wav_path, "rb") as f:
        audio = f.read()
    boundary = "----esp32boundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="audio"; filename="test.wav"\r\n'
        f"Content-Type: audio/wav\r\n\r\n"
    ).encode("utf-8") + audio + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        URL, data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )

    t0 = time.perf_counter()
    first = None
    total = 0
    with urllib.request.urlopen(req) as resp:
        while True:
            chunk = resp.read(2048)      # 一小塊一小塊收，收到就是「串流到了」
            if not chunk:
                break
            if first is None:
                first = time.perf_counter()   # 記下第一次收到聲音的時刻
            total += len(chunk)
    end = time.perf_counter()

    if first is None:
        print("沒收到任何聲音，檢查後端有沒有在跑、音檔路徑對不對。")
        return
    print(f"第一次聽到聲音：{first - t0:.2f}s   ← 使用者的體感延遲")
    print(f"全部收完：     {end - t0:.2f}s   （共 {total} bytes）")
    print(f"串流省下的等待：約 {end - first:.2f}s（這段時間使用者已經在聽，不是乾等）")


if __name__ == "__main__":
    wav = sys.argv[1] if len(sys.argv) > 1 else "tests/audio/test-time-weather-zh.m4a"
    print(f"打 {URL}（用 {wav}）…")
    run(wav)
