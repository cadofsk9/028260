import streamlit as st
import pandas as pd
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta

st.set_page_config(page_title="삼성물산 NAV 대시보드", page_icon="📊", layout="wide")

# ─────────────────────────────────────────────────────────────
# 상수 (수동 업데이트 필요 항목)
# ─────────────────────────────────────────────────────────────

# 삼성물산 발행주식수 (2026.3.13 감자 완료 기준)
SHARES_CT = 162_168_981

# 삼성물산 보유 관계사 주식수
HOLDINGS = {
    "삼성전자":        {"code": "005930", "shares": 298_818_100},
    "삼성바이오로직스":  {"code": "207940", "shares": 19_932_350},
    "삼성에피스홀딩스":  {"code": "0126Z0", "shares": 10_714_354},
    "삼성생명보험":     {"code": "032830", "shares": 38_688_000},
    "삼성에스디에스":   {"code": "018260", "shares": 13_215_822},
    "삼성중공업":       {"code": "010140", "shares": 989_379},
    "삼성이앤에이":     {"code": "028050", "shares": 13_668_989},
}

# 컨센서스 영업이익 (분기별 수동 업데이트)  ← 업데이트 시 이 두 줄만 수정
CT_OP_PROFIT_2026  = 39_060.7   # 삼성물산 연결 2026E 컨센서스 영업이익 (억원)
BIO_OP_PROFIT_2026 = 24_007.7   # 삼성바이오로직스 2026E 컨센서스 영업이익 (억원)

ADJ_OP_PROFIT = CT_OP_PROFIT_2026 - BIO_OP_PROFIT_2026  # = 15,053.0억원

TAX_RATE = 0.22
EV_MULT  = 10

# ─────────────────────────────────────────────────────────────
# 영업가치 계산
# ─────────────────────────────────────────────────────────────
nopat_val       = ADJ_OP_PROFIT * (1 - TAX_RATE)
operating_value = nopat_val * EV_MULT   # 억원

# ─────────────────────────────────────────────────────────────
# 주가 조회 (네이버증권 → yfinance 순으로 시도)
# ─────────────────────────────────────────────────────────────
@st.cache_data(ttl=600)
def get_price(code: str) -> tuple[int | None, str]:
    """(현재가, 출처) 반환. 실패 시 (None, '')"""
    # 1차: 네이버증권 HTML 스크래핑
    try:
        url = f"https://finance.naver.com/item/sise.naver?code={code}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        r = requests.get(url, headers=headers, timeout=5)
        r.encoding = "euc-kr"
        soup = BeautifulSoup(r.text, "html.parser")
        tag = soup.select_one("#_nowVal")
        if tag and tag.text.strip():
            return int(tag.text.replace(",", "")), "네이버증권"
    except Exception:
        pass

    # 2차: yfinance (.KS suffix)
    try:
        import yfinance as yf
        ticker = yf.Ticker(f"{code}.KS")
        info = ticker.fast_info
        price = int(info.get("lastPrice") or info.get("regularMarketPrice") or 0)
        if price > 0:
            return price, "Yahoo Finance"
    except Exception:
        pass

    return None, ""


# ─────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────
st.title("📊 삼성물산 NAV 대시보드")

now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
st.caption(f"조회 시각: {now_str}  |  주가: 네이버증권 (실패 시 Yahoo Finance 대체)")

st.divider()

# ──────────────────────────────────────────────────────────────
# ① 영업가치
# ──────────────────────────────────────────────────────────────
st.subheader("① 영업가치")

st.info(
    "**[산출 수식]**\n\n"
    f"삼성물산 조정 영업이익 (2026E)\n"
    f"= 삼성물산 연결 컨센서스({CT_OP_PROFIT_2026:,.1f}억) − 삼성바이오로직스({BIO_OP_PROFIT_2026:,.1f}억)\n"
    f"= **{ADJ_OP_PROFIT:,.1f}억원**\n\n"
    f"NOPAT = {ADJ_OP_PROFIT:,.1f} × (1 − {TAX_RATE:.0%}) = **{nopat_val:,.1f}억원**\n\n"
    f"영업가치 = {nopat_val:,.1f} × {EV_MULT}배 = **{operating_value:,.0f}억원**"
)

c1, c2, c3 = st.columns(3)
c1.metric("조정 영업이익 (2026E)", f"{ADJ_OP_PROFIT:,.0f} 억원",
          help="삼성물산 연결 − 삼성바이오로직스 (연결종속법인 100% 차감)")
c2.metric(f"NOPAT (법인세 {TAX_RATE:.0%})", f"{nopat_val:,.0f} 억원")
c3.metric(f"영업가치 (NOPAT × {EV_MULT}x)", f"{operating_value:,.0f} 억원")

st.divider()

# ──────────────────────────────────────────────────────────────
# ② 관계사 지분가치
# ──────────────────────────────────────────────────────────────
st.subheader("② 관계사 지분가치")

rows      = []
total_inv = 0.0
sources   = set()

for name, info in HOLDINGS.items():
    price, src = get_price(info["code"])
    if src:
        sources.add(src)
    if price is not None:
        val = price * info["shares"] / 1e8
        total_inv += val
        rows.append({
            "종목":           name,
            "종목코드":        info["code"],
            "보유주식수 (주)":  info["shares"],
            "현재가 (원)":     price,
            "지분가치 (억원)":  round(val, 0),
        })
    else:
        rows.append({
            "종목":           name,
            "종목코드":        info["code"],
            "보유주식수 (주)":  info["shares"],
            "현재가 (원)":     None,
            "지분가치 (억원)":  None,
        })

df = pd.DataFrame(rows)

# 표 포매팅
def fmt_int(x):
    return f"{int(x):,}" if pd.notna(x) and x is not None else "조회실패"

styled = df.style.format({
    "보유주식수 (주)":  "{:,.0f}",
    "현재가 (원)":     fmt_int,
    "지분가치 (억원)":  lambda x: f"{int(x):,}" if pd.notna(x) and x is not None else "-",
})

st.dataframe(styled, use_container_width=True, hide_index=True)

c1, c2 = st.columns([1, 3])
c1.metric("지분가치 합계", f"{total_inv:,.0f} 억원")
if sources:
    c2.caption(f"주가 출처: {', '.join(sources)}")

st.divider()

# ──────────────────────────────────────────────────────────────
# ③ NAV 합산 vs 시가총액
# ──────────────────────────────────────────────────────────────
st.subheader("③ NAV 합산 vs 삼성물산 시가총액")

total_nav = operating_value + total_inv
ct_price, ct_src = get_price("028260")
market_cap = ct_price * SHARES_CT / 1e8 if ct_price else None

c1, c2, c3 = st.columns(3)
c1.metric("영업가치",  f"{operating_value:,.0f} 억원")
c2.metric("지분가치",  f"{total_inv:,.0f} 억원")
c3.metric("NAV 합계", f"{total_nav:,.0f} 억원",
          help="영업가치 + 관계사 지분가치")

st.write("")

if market_cap and ct_price:
    discount   = (1 - market_cap / total_nav) * 100
    nav_per_sh = total_nav * 1e8 / SHARES_CT

    c1, c2, c3 = st.columns(3)
    c1.metric(
        "삼성물산 시가총액",
        f"{market_cap:,.0f} 억원",
        help=f"현재가 {ct_price:,}원 × {SHARES_CT:,}주 ({ct_src})",
    )
    c2.metric(
        "NAV 대비 할인율",
        f"{discount:.1f}%",
        delta="할인" if discount > 0 else "프리미엄",
        delta_color="inverse",
    )
    c3.metric(
        "주당 NAV",
        f"{nav_per_sh:,.0f} 원",
        delta=f"현재가 {ct_price:,}원 대비 {(nav_per_sh/ct_price - 1)*100:.1f}%",
    )
else:
    st.warning("삼성물산(028260) 현재가를 조회하지 못했습니다.")

st.divider()
st.caption(
    "※ 컨센서스 영업이익은 분기별 수동 업데이트 필요 (app.py 상단 CT_OP_PROFIT_2026, BIO_OP_PROFIT_2026 수정)  \n"
    "※ 주가는 장중에는 실시간, 장 마감 후에는 종가 기준"
)