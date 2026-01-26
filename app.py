import streamlit as st
import pandas as pd
import requests
from datetime import datetime

# ==========================================
# 1. 設定・データ取得関数 (Open-Meteo API)
# ==========================================

# 天気コードを日本語に変換する辞書
WEATHER_CODE_MAP = {
    0: "快晴", 1: "晴れ", 2: "曇り", 3: "曇り",
    45: "霧", 48: "霧",
    51: "霧雨", 53: "霧雨", 55: "霧雨",
    61: "雨", 63: "雨", 65: "雨",
    80: "にわか雨", 81: "にわか雨", 82: "激しい雨",
    95: "雷雨", 96: "雷雨", 99: "激しい雷雨"
}

def get_weather_data(lat, lon):
    """Open-Meteo APIから天気予報を取得する関数"""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,precipitation_probability,weathercode",
        "timezone": "Asia/Tokyo",
        "forecast_days": 1  # 今日の分だけ取得
    }
    
    try:
        response = requests.get(url, params=params)
        data = response.json()
        
        hourly = data["hourly"]
        df = pd.DataFrame({
            "time": pd.to_datetime(hourly["time"]),
            "temp": hourly["temperature_2m"],
            "rain_prob": hourly["precipitation_probability"],
            "weather_code": hourly["weathercode"]
        })
        
        # 天気コードを日本語変換（辞書になければ'その他'）
        df['weather'] = df['weather_code'].map(lambda x: WEATHER_CODE_MAP.get(x, "その他"))
        
        # 現在時刻以降のデータを抽出（過去の予報は捨てる）
        now = datetime.now()
        df = df[df['time'] >= now].copy()
        
        return df.head(12)  # 向こう12時間分を返す
        
    except Exception as e:
        st.error(f"天気データの取得に失敗しました: {e}")
        return pd.DataFrame()

# ==========================================
# 2. 予測ロジック (アルゴリズム)
# ==========================================

def calculate_score(row, is_sale_day):
    """
    天気・気温・時間・競合状況から「客足スコア」を算出
    """
    score = 100 # 基本点
    
    # --- 天気要因 ---
    # 雨予報（降水確率50%以上 または 雨コード）
    if row['rain_prob'] >= 50 or "雨" in row['weather']:
        score -= 30
    elif "曇" in row['weather']:
        score -= 5
        
    # --- 気温要因 ---
    # 極端に寒い/暑いと客足が鈍る
    if row['temp'] < 5 or row['temp'] > 32:
        score -= 10
        
    # --- 時間帯要因 (スーパーのピークタイム補正) ---
    hour = row['time'].hour
    if 16 <= hour <= 18:  # 夕方のゴールデンタイム
        score += 15
    elif hour >= 20:      # 閉店間際
        score -= 10

    # --- 競合店要因 (手動入力) ---
    if is_sale_day:
        score -= 15

    # 0〜100点の間に収める
    return max(0, min(100, score))

def get_action_message(score):
    """スコアに応じたアクション提案"""
    if score < 50:
        return "🚨 警戒: 客足少。早めの値下げ推奨 (30分前倒し)"
    elif score < 75:
        return "⚠️ 注意: 売れ行きを注視。POPで訴求強化"
    else:
        return "✅ 順調: 定価販売を継続。補充優先"

# ==========================================
# 3. アプリ画面構築 (Streamlit)
# ==========================================

st.set_page_config(page_title="鮮魚部門 客足予測アプリ", page_icon="🐟")

st.title("🐟 鮮魚部門 客足予測AI")
st.markdown("リアルタイム天気と競合情報から、**最適な値下げタイミング**を算出します。")

# --- サイドバー設定 ---
st.sidebar.header("設定")
st.sidebar.markdown("店舗の位置情報")
# デフォルトは東京駅周辺。自分の店舗の緯度経度に変えてください
latitude = st.sidebar.number_input("緯度", value=38.26893652208579, format="%.4f")
longitude = st.sidebar.number_input("経度", value=140.76003530893607, format="%.4f")

st.sidebar.markdown("---")
st.sidebar.markdown("本日の外部要因")
# ここが「後で追加する競合情報」の手動スイッチ版です
is_competitor_sale = st.sidebar.checkbox("近隣スーパーの特売日", value=False)

if st.sidebar.button("予測を更新"):
    st.cache_data.clear() # キャッシュクリア

# --- メイン処理 ---
df_weather = get_weather_data(latitude, longitude)

if not df_weather.empty:
    # スコア計算を実行
    df_weather['score'] = df_weather.apply(lambda x: calculate_score(x, is_competitor_sale), axis=1)
    df_weather['action'] = df_weather['score'].apply(get_action_message)
    
    # 時間表示を見やすく加工
    df_weather['DisplayTime'] = df_weather['time'].dt.strftime('%H:%M')

    # 直近（今の時間）の状況を表示
    current = df_weather.iloc[0]
    
    st.subheader(f"現在 ({current['DisplayTime']}) の状況判断")
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("天気", f"{current['weather']}", f"{current['temp']}℃")
    with col2:
        st.metric("予測客足スコア", f"{int(current['score'])}点", delta_color="normal")
    with col3:
        # スコアによって色を変える
        if current['score'] < 50:
            st.error(current['action'])
        elif current['score'] < 75:
            st.warning(current['action'])
        else:
            st.success(current['action'])

    # グラフ表示
    st.subheader("今後の客足推移グラフ")
    st.line_chart(df_weather.set_index('DisplayTime')['score'])
    
    # 詳細データテーブル
    st.subheader("詳細データ")
    # 見やすい列だけ表示
    display_cols = ['DisplayTime', 'weather', 'rain_prob', 'temp', 'score', 'action']
    st.dataframe(
        df_weather[display_cols].style.applymap(
            lambda x: 'color: red; font-weight: bold;' if '警戒' in str(x) else '', subset=['action']
        )
    )

else:
    st.write("データを取得できませんでした。ネットワーク環境を確認してください。")

