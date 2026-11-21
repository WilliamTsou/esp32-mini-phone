"""
M0 基準線量測 — 對 /voice 連打 N 次，算出每階段的 p50 / p95 / max。

用法（後端要先跑著，在 backend/ 執行）：
    python tests/benchmark.py tests/test.wav 10 3
                               ^錄音       ^次數 ^每次間隔秒

工程師思維，這支腳本示範四件事：
  1. 量「分布」不是量「一次」：跑很多次，看 p50 / p95，因為延遲會抖。
  2. 先暖機（warmup）：第一次通常特別慢（模型剛載入），不計入基準線。
  3. 容錯：單一請求失敗 → 記錄下來、繼續跑，絕不讓整個量測崩潰。
  4. 放慢速度：免費 API 有「每分鐘幾次」的限流，打太快會被擋（429）。
     間隔幾秒，量到的才是你程式的速度，不是被限流卡住的速度。
"""

import sys
import csv
import time
import urllib.request

URL = "http://127.0.0.1:8000/voice"
METRICS = "metrics.csv"


def send_voice(wav_path: str) -> None:
    """送一次錄音到 /voice（手動組 multipart，跟 ESP32 之後要做的一樣）。"""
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
    with urllib.request.urlopen(req) as resp:
        resp.read()   # 聲音收回來就丟掉，這裡只在乎有沒有成功


def count_rows() -> int:
    """metrics.csv 目前有幾列資料（不含標題）。"""
    try:
        with open(METRICS, newline="", encoding="utf-8") as f:
            return sum(1 for _ in csv.DictReader(f))
    except FileNotFoundError:
        return 0


def read_rows_after(start: int) -> list[dict]:
    """讀 metrics.csv 中第 start 列之後的資料（這次量測新增的成功樣本）。"""
    with open(METRICS, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))[start:]


def percentile(values: list[float], p: float) -> float:
    """
    第 p 百分位：把數字由小到大排好，取第 p% 位置的值（線性內插）。
    例：p95 = 95% 的請求都比這個快，只有最慢的 5% 超過它。
    """
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * (p / 100)
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def report(rows: list[dict]) -> None:
    stages = [
        ("STT 聲音轉文字", "stt_s"),
        ("LLM 問答",       "llm_s"),
        ("TTS 文字轉語音", "tts_s"),
        ("TOTAL 總共",     "total_s"),
    ]
    print(f"\n=== 基準線（{len(rows)} 個成功樣本，單位：秒）===")
    print(f"{'階段':<16}{'p50':>8}{'p95':>8}{'max':>8}")
    for name, key in stages:
        vals = [float(r[key]) for r in rows]
        print(f"{name:<16}{percentile(vals,50):>8.2f}{percentile(vals,95):>8.2f}{max(vals):>8.2f}")
    print("\n看哪一列的數字最大，那就是最該優化的地方（通常是 LLM 或 TTS）。")


def main() -> None:
    wav = sys.argv[1] if len(sys.argv) > 1 else "tests/test.wav"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    delay = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0

    print("暖機一次（不計入）…")
    try:
        send_voice(wav)
    except Exception as e:
        print(f"  暖機失敗（先略過）：{e}")

    start = count_rows()   # 記下暖機後的列數，之後只分析新增的成功樣本
    print(f"開始量測：對 {URL} 連打 {n} 次，每次間隔 {delay}s（用 {wav}）")

    ok = fail = 0
    for i in range(n):
        t = time.perf_counter()
        try:
            send_voice(wav)
            ok += 1
            print(f"  第 {i+1}/{n} ✓ 來回 {time.perf_counter()-t:.2f}s")
        except Exception as e:
            fail += 1
            print(f"  第 {i+1}/{n} ✗ 失敗：{e}")
        time.sleep(delay)   # 放慢，別把免費額度打爆

    print(f"\n完成：成功 {ok} 次、失敗 {fail} 次")
    rows = read_rows_after(start)
    if rows:
        report(rows)
    else:
        print("沒有成功的樣本，無法算基準線——多半是免費額度被限流，把間隔調大再試。")


if __name__ == "__main__":
    main()
