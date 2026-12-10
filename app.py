import os
import io
import time
import streamlit as st
import speech_recognition as sr
from pykakasi import kakasi
from deep_translator import GoogleTranslator
from PIL import Image

# --- ページ基本設定 ---
st.set_page_config(page_title="音声文字変換＋翻訳", layout="wide")

# --- 誤字修正マッピング ---
correction_map = {
    "こんにちわ": "こんにちは", "ありがと": "ありがとう", "あざす": "ありがとうございます",
    "わかった": "分かりました", "ごご": "午後", "形": "肩", "審査": "検査",
    "代": "台", "モネ": "胸", "群れ": "胸", "今日ぶ": "胸部", "片": "肩",
    "ショーツ": "装置", "そうですね": "装置", "措置": "装置", "東武": "胸部",
    "クラブ": "胸部", "サーチ": "装置", "第二": "台に", "時台": "台に",
    "高知": "装置", "スポンジ": "装置", "トーチ": "装置", "LINE": "台", "当時": "装置",
}

# --- pykakasi 初期化 ---
@st.cache_resource
def get_kakasi():
    return kakasi()

kks = get_kakasi()

def to_hiragana(text):
    if not text:
        return ""
    result = kks.convert(text)
    return "".join([item['hira'] for item in result])

# --- セッション状態の初期化 ---
if "top_text" not in st.session_state:
    st.session_state.top_text = "話しかけてください。（通常表示 / 翻訳）"
if "bottom_text" not in st.session_state:
    st.session_state.bottom_text = "はなしかけてください。（ひらがな / 原文）"
if "current_image" not in st.session_state:
    st.session_state.current_image = None
if "font_size" not in st.session_state:
    st.session_state.font_size = 28
if "invert_colors" not in st.session_state:
    st.session_state.invert_colors = False
if "audio_key" not in st.session_state:
    st.session_state.audio_key = 0

# --- 画像検索ヘルパー関数 ---
IMAGE_FOLDER = "images"

def find_image_path(base_name):
    if not os.path.exists(IMAGE_FOLDER):
        return None
    target_no_ext = os.path.splitext(base_name)[0]
    for f in os.listdir(IMAGE_FOLDER):
        if os.path.splitext(f)[0] == target_no_ext:
            return os.path.join(IMAGE_FOLDER, f)
    return None

# --- テキスト・画像更新関数 ---
def set_display(top, bottom=None, img_name=None, clear_img=False):
    st.session_state.top_text = top
    st.session_state.bottom_text = bottom if bottom is not None else to_hiragana(top)
    if clear_img:
        st.session_state.current_image = None
    elif img_name:
        st.session_state.current_image = find_image_path(img_name)

# --- サイドバー（オプション設定エリア） ---
with st.sidebar:
    st.header("⚙️ オプション設定")
    
    user_name = st.selectbox("技師名:", ["南部", "黒田", "小坪", "白江", "吉田"])
    
    languages = {
        "日本語": "ja", "英語": "en", "中国語": "zh-CN",
        "韓国語": "ko", "フランス語": "fr", "ドイツ語": "de", "スペイン語": "es"
    }
    col_l1, col_l2 = st.columns(2)
    with col_l1:
        src_lang_label = st.selectbox("元言語", list(languages.keys()), index=0)
    with col_l2:
        dest_lang_label = st.selectbox("翻訳先", list(languages.keys()), index=0)
    
    src_lang = languages[src_lang_label]
    dest_lang = languages[dest_lang_label]

    swap_positions = st.checkbox("上下の表示を反転", value=False)
    st.session_state.invert_colors = st.checkbox("文字枠の白黒反転", value=st.session_state.invert_colors)
    st.session_state.font_size = st.select_slider("文字サイズ", options=[22, 28, 40, 52, 65], value=st.session_state.font_size)

# --- メイン画面デザイン ---
box_bg = "#000000" if st.session_state.invert_colors else "#FFFFFF"
box_fg = "#FFFFFF" if st.session_state.invert_colors else "#222222"
f_size = st.session_state.font_size

st.markdown(f"""
    <style>
    /* 画面全体の背景を水色に固定し、文字色を黒に固定 */
    .stApp {{
        background-color: #E0FFFF !important;
        color: #222222 !important;
    }}
    .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp label, .stApp span, .stApp div {{
        color: #222222;
    }}
    [data-testid="stSidebar"] {{
        background-color: #F0F8FF !important;
    }}
    [data-testid="stSidebar"] * {{
        color: #222222 !important;
    }}

    .block-container {{
        padding-top: 2.2rem !important;
        padding-bottom: 1rem !important;
    }}

    /* テキスト表示枠 */
    .text-box {{
        background-color: {box_bg} !important;
        color: {box_fg} !important;
        font-size: {f_size}px !important;
        font-weight: bold !important;
        padding: 16px !important;
        border-radius: 12px !important;
        border: 2px solid #87CEEB !important;
        min-height: 115px !important;
        margin-bottom: 10px !important;
        line-height: 1.35 !important;
        word-wrap: break-word !important;
    }}

    /* === 音声入力エリア（マイク・停止ボタン） === */
    [data-testid="stAudioInput"] > div {{
        min-height: 105px !important;
        padding: 10px 16px !important;
        border-radius: 16px !important;
        border: 3px solid #007BFF !important;
        background-color: #FFFFFF !important;
        display: flex !important;
        align-items: center !important;
        box-shadow: 0 3px 8px rgba(0, 123, 255, 0.15) !important;
        overflow: hidden !important;
    }}

    /* 左端の録音開始・停止ボタン（最初のbutton）だけを特大化 */
    [data-testid="stAudioInput"] > div > button:first-of-type,
    [data-testid="stAudioInput"] button[aria-label*="Record"],
    [data-testid="stAudioInput"] button[aria-label*="Stop"],
    [data-testid="stAudioInput"] button[aria-label*="録音"],
    [data-testid="stAudioInput"] button[aria-label*="停止"] {{
        width: 82px !important;
        height: 82px !important;
        min-width: 82px !important;
        min-height: 82px !important;
        border-radius: 50% !important;
        background-color: #FFEBEB !important;
        border: 3px solid #FF4B4B !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        margin-right: 12px !important;
    }}

    /* 左端のボタン内のアイコン（SVG）を巨大化 */
    [data-testid="stAudioInput"] > div > button:first-of-type svg,
    [data-testid="stAudioInput"] button[aria-label*="Record"] svg,
    [data-testid="stAudioInput"] button[aria-label*="Stop"] svg,
    [data-testid="stAudioInput"] button[aria-label*="録音"] svg,
    [data-testid="stAudioInput"] button[aria-label*="停止"] svg {{
        width: 46px !important;
        height: 46px !important;
        fill: #FF2B2B !important;
        color: #FF2B2B !important;
    }}

    /* 録音終了後に右上に出る不要なボタン（ダウンロード・ゴミ箱・再生等）を完全に非表示 */
    [data-testid="stAudioInput"] button:not(:first-of-type),
    [data-testid="stAudioInput"] button[aria-label*="Download"],
    [data-testid="stAudioInput"] button[aria-label*="Delete"],
    [data-testid="stAudioInput"] button[aria-label*="Clear"],
    [data-testid="stAudioInput"] button[aria-label*="Play"],
    [data-testid="stAudioInput"] button[aria-label*="ダウンロード"],
    [data-testid="stAudioInput"] button[aria-label*="削除"],
    [data-testid="stAudioInput"] button[aria-label*="再生"] {{
        display: none !important;
    }}

    /* 録音時間（00:00）の文字スタイル */
    [data-testid="stAudioInput"] time,
    [data-testid="stAudioInput"] span {{
        background-color: transparent !important;
        color: #222222 !important;
        font-size: 20px !important;
        font-weight: bold !important;
    }}

    /* 通常の操作ボタン（コメント削除・ショートカット） */
    div.stButton > button {{
        background-color: #FFFFFF !important;
        color: #222222 !important;
        border: 2px solid #87CEEB !important;
        border-radius: 12px !important;
        min-height: 52px !important;
        font-size: 17px !important;
        font-weight: bold !important;
        box-shadow: 0 2px 4px rgba(0,0,0,0.08) !important;
    }}
    div.stButton > button:active {{
        background-color: #E6F3FF !important;
    }}
    </style>
""", unsafe_allow_html=True)

# --- 音声入力エリア ---
st.markdown("### 🎤 音声入力")

col_mic, col_clear = st.columns([3.5, 1.2], vertical_alignment="bottom")

with col_mic:
    audio_value = st.audio_input(
        "赤いボタンを押して話す → 四角ボタンで変換",
        key=f"mic_input_{st.session_state.audio_key}"
    )

with col_clear:
    if st.button("🗑️ コメント削除", use_container_width=True):
        set_display("", "")
        st.session_state.audio_key += 1
        st.rerun()

# 音声が録音されたら文字変換し、マイクバー自体は即座に初期状態へ戻す
if audio_value is not None:
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(audio_value) as source:
            audio_data = recognizer.record(source)
        
        raw_text = recognizer.recognize_google(audio_data, language="ja-JP")
        
        corrected_text = raw_text
        for wrong, correct in correction_map.items():
            corrected_text = corrected_text.replace(wrong, correct)

        if dest_lang != "ja":
            translated_text = GoogleTranslator(source=src_lang, target=dest_lang).translate(corrected_text)
            set_display(translated_text, corrected_text)
        else:
            set_display(corrected_text, to_hiragana(corrected_text))
            
    except sr.UnknownValueError:
        set_display("聞き取れませんでした。", "ききとれませんでした。")
    except Exception as e:
        set_display(f"エラーが発生しました: {e}", "")
    finally:
        # 変換完了後、マイク欄を初期状態に戻して不要なボタン表示を防ぎ、すぐ次を録音できるようにする
        st.session_state.audio_key += 1
        st.rerun()

# --- メイン表示エリア ---
col_left, col_right = st.columns([1.2, 1])

with col_left:
    disp_top = st.session_state.bottom_text if swap_positions else st.session_state.top_text
    disp_bottom = st.session_state.top_text if swap_positions else st.session_state.bottom_text

    st.markdown(f'<div class="text-box">{disp_top}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="text-box">{disp_bottom}</div>', unsafe_allow_html=True)

with col_right:
    if st.session_state.current_image and os.path.exists(st.session_state.current_image):
        img = Image.open(st.session_state.current_image)
        st.image(img, use_container_width=True)
    else:
        st.info("ここに案内画像が表示されます")

# --- 定型文・操作ボタンエリア ---
st.markdown("---")
st.markdown("**📋 検査案内ショートカット（タップで切替）**")

b_col1, b_col2, b_col3, b_col4 = st.columns(4)

with b_col1:
    if st.button("挨拶 (A)", use_container_width=True):
        set_display(f"こんにちは。放射線技師の{user_name}です。よろしくお願いします。", clear_img=True)
        st.rerun()
    if st.button("文字サイズ確認 (1-3)", use_container_width=True):
        set_display("文字の大きさはどれがいいですか？", "モジノオオキサハドレガイイデスカ？", img_name="スライド2")
        st.rerun()

with b_col2:
    if st.button("白黒反転切替 (4)", use_container_width=True):
        st.session_state.invert_colors = not st.session_state.invert_colors
        img_target = "スライド1" if st.session_state.invert_colors else "スライド2"
        set_display("白黒どっちが見やすいですか？", img_name=img_target)
        st.rerun()
    if st.button("装置の説明 (Z)", use_container_width=True):
        set_display("こちらの装置を使って撮影していきます。", img_name="装置")
        st.rerun()

with b_col3:
    if st.button("胸部撮影ポーズ (Q)", use_container_width=True):
        set_display("手の甲を腰に付けてください。", img_name="胸部撮影")
        st.rerun()
    if st.button("息吸い→止め (W)", use_container_width=True):
        set_display("大きく息を吸って。", img_name="息吸い")
        st.rerun()

with b_col4:
    if st.button("楽にしてください (E)", use_container_width=True):
        set_display("楽にしてください。", img_name="楽にする")
        st.rerun()
    if st.button("検査終了 (R) / クリア", use_container_width=True):
        set_display("これで検査は終わりです。お疲れ様でした。", clear_img=True)
        st.rerun()