"""
工具層（tools / function calling）— AI 可以呼叫的「動作」。

AI 不會自己知道「現在幾點」「天氣如何」，所以我們給它工具，讓它自己決定要不要查。
三個部分：
  1. 每個工具的真動作（get_time / get_weather）。
  2. TOOLS：告訴 Claude 有哪些工具、什麼時候用、要哪些參數（input_schema）。
  3. run_tool：AI 決定用哪個工具後，這裡真的去執行它。

之後接上硬體（喇叭、4G），只要改每個函式「裡面」做的事，AI 判斷邏輯完全不用改。
這一層不依賴別的檔，所以 llm / agent 都能安心 import。
"""

import json
import datetime
import urllib.parse
import urllib.request


# ---- 每個工具的真動作 ----
def get_time() -> str:
    """回現在時間。"""
    week = ["一", "二", "三", "四", "五", "六", "日"][datetime.datetime.now().weekday()]
    return datetime.datetime.now().strftime(f"現在是 %Y-%m-%d（星期{week}）%H:%M")


def get_weather(city: str) -> str:
    """用免費的 Open-Meteo 查天氣（不用金鑰）。先把城市名查成經緯度，再查天氣。"""
    try:
        geo_url = ("https://geocoding-api.open-meteo.com/v1/search?count=1&name="
                   + urllib.parse.quote(city))
        geo = json.load(urllib.request.urlopen(geo_url, timeout=10))
        if not geo.get("results"):
            return f"找不到「{city}」這個城市。"
        loc = geo["results"][0]
        lat, lon = loc["latitude"], loc["longitude"]
        w_url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}"
                 f"&longitude={lon}&current=temperature_2m")
        w = json.load(urllib.request.urlopen(w_url, timeout=10))
        temp = w["current"]["temperature_2m"]
        return f"{city} 現在氣溫約 {temp}°C。"
    except Exception as e:
        return f"查天氣失敗：{e}"


# ---- 工具清單：交給 Claude 看，讓它判斷何時用 ----
TOOLS = [
    {
        "name": "get_time",
        "description": "取得現在的日期和時間。使用者問現在幾點、今天幾號、禮拜幾時呼叫。",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_weather",
        "description": "查詢某個城市現在的天氣。使用者問天氣、氣溫時呼叫。",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名，例如 台北、Tokyo"}
            },
            "required": ["city"],
        },
    },
]


# ---- 派工：AI 說要用哪個工具，這裡真的執行 ----
def run_tool(name: str, tool_input: dict) -> str:
    """AI 決定要用哪個工具後，這裡真的去執行它。"""
    if name == "get_time":
        return get_time()
    if name == "get_weather":
        return get_weather(tool_input.get("city", ""))
    return f"未知的工具：{name}"
