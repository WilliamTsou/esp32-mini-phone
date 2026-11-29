"""
工具層（tools / function calling）— AI 可以呼叫的「動作」。

V2.2 加了兩層快取，打掉「查天氣很慢」的網路延遲：
  - _geo_cache：城市 → 經緯度。城市座標不會變，查過就永久記住，跳過 geocoding 那次網路。
  - _weather_cache：城市 → (結果, 到期時間)。同城市 5 分鐘內不重查，直接回上次結果。
快取命中時完全不用上網，從「兩次 HTTP」變成「0 次」。
"""

import json
import time
import datetime
import urllib.parse
import urllib.request


# ---- 快取（單一使用者，用簡單的 dict 就夠；多使用者才需要加鎖）----
_geo_cache: dict[str, tuple[float, float]] = {}     # 城市 → (lat, lon)，永久
_weather_cache: dict[str, tuple[str, float]] = {}   # 城市 → (回答文字, 到期時間戳)
_WEATHER_TTL = 300                                  # 天氣快取有效 300 秒（5 分鐘）


# ---- 每個工具的真動作 ----
def get_time() -> str:
    """回現在時間。"""
    week = ["一", "二", "三", "四", "五", "六", "日"][datetime.datetime.now().weekday()]
    return datetime.datetime.now().strftime(f"現在是 %Y-%m-%d（星期{week}）%H:%M")


def _geocode(city: str) -> tuple[float, float]:
    """城市名 → 經緯度。查過的城市記在 _geo_cache，之後直接命中、不再上網。"""
    if city in _geo_cache:
        print(f"[cache] geocode 命中：{city}")
        return _geo_cache[city]
    geo_url = ("https://geocoding-api.open-meteo.com/v1/search?count=1&name="
               + urllib.parse.quote(city))
    geo = json.load(urllib.request.urlopen(geo_url, timeout=10))
    if not geo.get("results"):
        raise ValueError(f"找不到「{city}」這個城市。")
    loc = geo["results"][0]
    coord = (loc["latitude"], loc["longitude"])
    _geo_cache[city] = coord
    return coord


def get_weather(city: str) -> str:
    """查某城市現在天氣。先看天氣快取；沒命中才上網（geocoding 也走快取）。"""
    now = time.time()
    hit = _weather_cache.get(city)
    if hit and hit[1] > now:          # 快取還沒過期 → 直接回，不上網
        print(f"[cache] weather 命中：{city}")
        return hit[0]
    try:
        lat, lon = _geocode(city)
        w_url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}"
                 f"&longitude={lon}&current=temperature_2m")
        w = json.load(urllib.request.urlopen(w_url, timeout=10))
        temp = w["current"]["temperature_2m"]
        text = f"{city} 現在氣溫約 {temp}°C。"
        _weather_cache[city] = (text, now + _WEATHER_TTL)   # 存進快取
        return text
    except ValueError as e:
        return str(e)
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
