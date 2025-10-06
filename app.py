from typing import Optional, Tuple, List, Dict
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import requests
from decimal import Decimal, ROUND_HALF_UP




BASE = "https://www.u7buy.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LanyScraper/1.0)"}

def q(d: Decimal, pattern: str) -> Decimal:
    return d.quantize(Decimal(pattern), rounding=ROUND_HALF_UP)

def resolve_spu(game_name: str) -> str:
    r = requests.get(
        f"{BASE}/prod-api/product/api/fifa/game/info",
        params={"gameName": game_name}, headers=HEADERS, timeout=15
    )
    r.raise_for_status()
    return r.json()["data"]["fifaCoinsSpuId"]

def get_platforms(game_url: str):
    r = requests.get(
        f"{BASE}/prod-api/product/api/fifa/coins/plat/list",
        params={"gameUrl": game_url}, headers=HEADERS, timeout=15
    )
    r.raise_for_status()
    return r.json()["data"]  # [{platId, platName, url}, ...]

def _bucket(name: str) -> str:
    n = name.lower()
    if "ps" in n: return "ps"
    if "xbox" in n: return "xbox"
    if "pc" in n: return "pc"
    return n

def select_platform_id(platforms, want: str = "PS") -> Tuple[str, str]:
    want = want.lower()
    for p in platforms:
        if _bucket(p["platName"]) == want:
            return p["platId"], p["platName"]
    raise RuntimeError(f"Platform '{want}' not found")

def get_coins_list(spu_id: str, platform_id: str):
    r = requests.get(
        f"{BASE}/prod-api/product/api/fifa/coins/list",
        params={"platformId": platform_id, "spuId": spu_id},
        headers=HEADERS, timeout=20
    )
    r.raise_for_status()
    return r.json()["data"]  # { platId, platName, coinPrice, coinsList: [...] }

def build_rows(data) -> List[Dict]:
    unit = Decimal(str(data["coinPrice"]))  # USD per 1K (displayed)
    out = []
    for sku in data["coinsList"]:
        k = Decimal(str(sku["value"]))                 # thousands
        bonus_k = Decimal(str(sku["bonusCoins"]))      # thousands
        price_usd = Decimal(str(sku["priceUsd"]))      # exact USD
        denom = (k + bonus_k) if (k + bonus_k) != 0 else Decimal("1")
        eff_unit = price_usd / denom                   # effective $/1K incl bonus
        out.append({
            "name": sku["name"],
            "coins_k": float(q(k, "1")),
            "bonus_k": float(q(bonus_k, "1")),
            "price_usd": float(q(price_usd, "1.0000")),
            "usd_per_1k_displayed": float(q(unit, "1.00000")),
            "usd_per_1k_effective": float(q(eff_unit, "1.00000")),
            "eta": sku["deliveryTime"]
        })
    return out

app = FastAPI(title="U7BUY Coins API", version="0.1")

# CORS so your React app (5173/3000) can call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174", "http://127.0.0.1:5174",
        "http://localhost:3000", "http://127.0.0.1:3000"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/coins")
def coins(
    platformName: str = Query("PS", description="PS | XBOX | PC"),
    gameName: str = Query("FC 26"),
    gameUrl: str = Query("/fc26"),
    platformId: Optional[str] = None,
    spuId: Optional[str] = None,
):
    # Resolve IDs at runtime if not provided
    if not spuId:
        spuId = resolve_spu(gameName)
    if not platformId:
        platforms = get_platforms(gameUrl)
        platformId, platform_label = select_platform_id(platforms, platformName)
    data = get_coins_list(spuId, platformId)

    rows = build_rows(data)
    return {
        "platName": data["platName"],
        "platId": data["platId"],
        "unitUSDPer1K": data["coinPrice"],
        "rows": rows
    }
