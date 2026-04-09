import sys
import os
import streamlit as st
import subprocess
from datetime import datetime

# Version and Release Date
VERSION = "v3.0.0"
RELEASE_DATE = "2026-04-05"

# sys.path に core や tools へのパスを追加
_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_DIR, '..', 'core'))

# Core モジュールのインポート
import orchestrator
import importlib
importlib.reload(orchestrator)
from orchestrator import run as orchestrator_run, CONTAINER_NAME
from brain import get_connection, get_brain_stats, search as brain_search, get_body as brain_get_body, get_top_tags, init_db as brain_init_db
from crawler_status import get_all_status

# スレッド保存DBのインポート
import thread_db
thread_db.init_db()

# 長期記憶DB(brain)の初期化
brain_init_db()

st.set_page_config(
    page_title="Sato Digital Clone",
    page_icon="🦞",
    layout="wide",
)

# ----------------------------------------------------------------------
# プレミアムデザイン (Custom CSS)
# ----------------------------------------------------------------------
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600&display=swap');

    html, body, [data-testid="stAppViewContainer"] {
        font-family: 'Outfit', sans-serif;
    }

    /* タイトルの適正化 */
    h1 {
        font-size: 1.8rem !important;
        font-weight: 600 !important;
        margin-bottom: 0.5rem !important;
    }
    h2 {
        font-size: 1.4rem !important;
        font-weight: 600 !important;
        margin-bottom: 0.8rem !important;
    }
    
    /* カードのスタイル洗練 */
    .discovery-card {
        background: rgba(255, 255, 255, 0.02);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 10px;
        padding: 16px;
        margin-bottom: 12px;
        transition: all 0.3s ease;
    }
    .discovery-card h3 {
        font-size: 1.1rem !important;
        margin: 0 0 8px 0 !important;
        color: #efefef !important;
    }
    
    .discovery-card:hover {
        background: rgba(255, 255, 255, 0.04);
        border-color: rgba(255, 75, 75, 0.2);
    }
    
    .metric-badge {
        display: inline-block;
        padding: 1px 6px;
        border-radius: 4px;
        font-size: 10px;
        font-weight: 600;
        text-transform: uppercase;
        margin-right: 6px;
    }
    .badge-hot { background: rgba(255, 75, 75, 0.2); color: #ff4b4b; border: 1px solid #ff4b4b; }
    .badge-new { background: rgba(0, 255, 127, 0.1); color: #00ff7f; border: 1px solid #00ff7f; }
    .badge-intel { background: rgba(30, 144, 255, 0.1); color: #1e90ff; border: 1px solid #1e90ff; }

    .stButton>button {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s ease;
        text-transform: none;
    }
    .stButton>button:hover {
        border-color: #ff4b4b !important;
        color: #ff4b4b !important;
        transform: translateY(-1px);
    }
    
    /* スクロールバーのカスタマイズ */
    ::-webkit-scrollbar { width: 6px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.2); border-radius: 3px; }

    /* サイドバーの洗練 */
    section[data-testid="stSidebar"] {
        border-right: 1px solid rgba(255, 255, 255, 0.05);
    }
    
    /* タブのスタイル */
    .stTabs [data-baseweb="tab-list"] {
        gap: 20px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 40px;
        white-space: pre-wrap;
        background-color: transparent;
        border-radius: 4px;
        color: #888;
    }
    .stTabs [aria-selected="true"] {
        color: #ff4b4b !important;
    }
    </style>
""", unsafe_allow_html=True)

# ----------------------------------------------------------------------
# 翻訳辞書データ (Bilingual UI Support)
# ----------------------------------------------------------------------
UI_TEXT = {
    "日本語": {
        "title": "🦞 {0} Digital Clone",
        "activity_monitor": "⚙️ エージェント稼働状況",
        "cost_tracker": "📊 最新コスト概算",
        "brain_stats": "🧠 脳のステータス",
        "total_knowledge": "蓄積知識数",
        "total_tags": "登録タグ数",
        "db_size": "DBサイズ",
        "active_crawlers": "🕸️ 稼働中のクローラー",
        "btn_refresh": "更新",
        "no_crawlers": "現在稼働中のクローラーはありません。",
        "type_patrol": "パトロール",
        "type_scrape": "アイデア収集",
        "progress": "進捗: {0} / {1} 件完了",
        "state": "状態: {0}",
        "data_size": "データ量: {0:.1f} KB",
        "tags_count": "取得タグ: {0} 件",
        "updated_at": "更新: {0}",
        "start_crawler": "🔍 クローラー起動",
        "url_target": "URL対象",
        "url_placeholder": "https://...",
        "btn_start_crawl": "クロール開始",
        "start_success": "クローラーを起動しました！",
        "start_failed": "起動に失敗しました: {0}",
        "url_warning": "URLは http から始まる必要があります",
        "chat_placeholder": "{0}に話しかける。(Shift+Enterで改行)",
        "spinner_msg": "思考部が推論を行っています...",
        "error_msg": "エラーが発生しました: {0}",
        "lbl_continue": "💬 スレッド継続モード",
        "lbl_new": "新 規",
        "btn_save_thread": "💾 このスレッドを保存",
        "btn_thread_list": "💬 スレッド一覧",
        "saved_success": "スレッドを専用データベースに保存しました！",
        "saved_failed": "保存に失敗しました: {0}",
        "hello_msg": "{0} Digital Clone に接続しました。何をお調べしますか？",
        "back_to_chat": "🔙 チャットに戻る",
        "thread_list_title": "過去のスレッド一覧",
        "no_threads": "保存されたスレッドはありません。",
        "log_viewer_title": "📜 システムログ (最新)",
        "log_refresh": "ログ更新",
        "btn_knowledge_lib": "📚 知識ライブラリ / Library",
        "lib_title": "📚 知識ライブラリ (長期記憶)",
        "lib_search_placeholder": "知識を検索...",
        "lib_no_results": "該当する知識が見つかりませんでした。",
        "lib_back": "🔙 戻る",
        "lib_tags": "🏷️ タグ:",
        "lib_source": "📍 出典:",
        "lib_created": "📅 登録日:"
    },
    "English": {
        "title": "🦞 {0} Digital Clone",
        "activity_monitor": "⚙️ Agent Activity",
        "cost_tracker": "📊 Latest Cost Est.",
        "brain_stats": "🧠 Brain Stats",
        "total_knowledge": "Total Knowledge",
        "total_tags": "Total Tags",
        "db_size": "DB Size",
        "active_crawlers": "🕸️ Active Crawlers",
        "btn_refresh": "Refresh",
        "no_crawlers": "No active crawlers currently running.",
        "type_patrol": "Patrol",
        "type_scrape": "Scrape Ideas",
        "progress": "Progress: {0} / {1} completed",
        "state": "Status: {0}",
        "data_size": "Data Size: {0:.1f} KB",
        "tags_count": "Tags Acquired: {0}",
        "updated_at": "Updated: {0}",
        "start_crawler": "🔍 Start Crawler",
        "url_target": "Target URL",
        "url_placeholder": "https://...",
        "btn_start_crawl": "Start Crawling",
        "start_success": "Crawler started successfully!",
        "start_failed": "Failed to start: {0}",
        "url_warning": "URL must start with http",
        "chat_placeholder": "Talk to {0}... (Press Ctrl+Enter to send)",
        "spinner_msg": "Thinking...",
        "error_msg": "An error occurred: {0}",
        "lbl_continue": "💬 Thread Continuation Mode",
        "lbl_new": "New",
        "btn_save_thread": "💾 Save This Thread",
        "saved_failed": "Failed to save: {0}",
        "hello_msg": "Connected to {0} Digital Clone. What would you like to know?",
        "back_to_chat": "🔙 Back to Chat",
        "thread_list_title": "Saved Thread History",
        "no_threads": "Saved threads not found.",
        "log_viewer_title": "📜 System Log (Latest)",
        "log_refresh": "Refresh Log",
        "btn_knowledge_lib": "📚 Knowledge Library / Library",
        "lib_title": "📚 Knowledge Library (Long-term Memory)",
        "lib_search_placeholder": "Search knowledge...",
        "lib_no_results": "No relevant knowledge found.",
        "lib_back": "🔙 Back",
        "lib_tags": "🏷️ Tags:",
        "lib_source": "📍 Source:",
        "lib_created": "📅 Created at:"
    }
}

# ----------------------------------------------------------------------
# サイドバーとセッションの設定
# ----------------------------------------------------------------------
with st.sidebar:
    def sidebar_title(text):
        st.markdown(
            f'<div style="border: 1px solid #4a4a4a; border-radius: 4px; padding: 2px 8px; '
            f'font-size: 13px; font-weight: bold; margin-bottom: 4px; margin-top: 6px; '
            f'display: inline-block; background-color: rgba(255, 255, 255, 0.05);">'
            f'{text}</div>',
            unsafe_allow_html=True
        )
    
    def compact_divider():
        st.markdown('<hr style="margin: 8px 0; border: none; border-top: 1px solid #4a4a4a;">', unsafe_allow_html=True)

    import json
    SETTINGS_FILE = os.path.join(_DIR, "..", "data", "settings.json")
    
    def get_python_executable():
        """仮想環境のPythonがあればそれ、なければシステムのpython3を返す"""
        # Windows: .venv/Scripts/python.exe
        venv_python_win = os.path.abspath(os.path.join(_DIR, "..", ".venv", "Scripts", "python.exe"))
        if os.path.exists(venv_python_win):
            return venv_python_win
        
        # Linux/WSL: .venv/bin/python3
        venv_python_linux = os.path.abspath(os.path.join(_DIR, "..", ".venv", "bin", "python3"))
        if os.path.exists(venv_python_linux):
            return venv_python_linux
            
        return sys.executable if sys.executable else "python3"
    
    def load_settings():
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "ui_lang": "日本語",
            "clone_name": "佐藤",
            "user_name": "ユーザー",
            "clone_avatar": None,
            "user_avatar": None,
            "ai_engine": "Gemini 2.5 Flash",
            "patrol_interval_hours": 6,
            "patrol_auto_start": True,
            "patrol_crawl_depth": 1
        }
        
    def save_settings(settings):
        os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)
        except Exception as e:
            st.error(f"設定の保存に失敗しました: {e}")

    # パトロールサイトファイルのパス
    PATROL_SITES_FILE = os.path.join(_DIR, "..", "patrol_sites.txt")
    if not os.path.exists(PATROL_SITES_FILE):
        PATROL_SITES_FILE = os.path.join(_DIR, "..", "data", "patrol_sites.txt")

    def _get_all_settings():
        """現在のセッション状態から全設定を辞書で返す"""
        return {
            "ui_lang": st.session_state["ui_lang"],
            "clone_name": st.session_state["clone_name"],
            "user_name": st.session_state["user_name"],
            "clone_avatar": st.session_state["clone_avatar"],
            "user_avatar": st.session_state["user_avatar"],
            "ai_engine": st.session_state["ai_engine"],
            "patrol_interval_hours": st.session_state.get("patrol_interval_hours", 6),
            "patrol_auto_start": st.session_state.get("patrol_auto_start", True),
            "patrol_crawl_depth": st.session_state.get("patrol_crawl_depth", 1),
            "patrol_max_topics": st.session_state.get("patrol_max_topics", 10),
        }

    # セッション状態の初期化 (Settings)
    if "settings_loaded" not in st.session_state:
        loaded = load_settings()
        st.session_state["ui_lang"] = loaded.get("ui_lang", "日本語")
        st.session_state["clone_name"] = loaded.get("clone_name", "佐藤")
        st.session_state["user_name"] = loaded.get("user_name", "ユーザー")
        st.session_state["clone_avatar"] = loaded.get("clone_avatar", None)
        st.session_state["user_avatar"] = loaded.get("user_avatar", None)
        st.session_state["ai_engine"] = loaded.get("ai_engine", "Gemini 2.5 Flash")
        st.session_state["patrol_interval_hours"] = loaded.get("patrol_interval_hours", 6)
        st.session_state["patrol_auto_start"] = loaded.get("patrol_auto_start", True)
        st.session_state["patrol_crawl_depth"] = loaded.get("patrol_crawl_depth", 1)
        st.session_state["patrol_max_topics"] = loaded.get("patrol_max_topics", 10)
        st.session_state["settings_loaded"] = True
    
    # ----------------------------------------------------------------------
    # 設定モーダルダイアログ
    # ----------------------------------------------------------------------
    @st.dialog("⚙️ システム設定 / System Settings")
    def settings_modal():
        st.markdown("### 👤 クローン名 / Clone Name")
        c_name = st.text_input(
            "Clone Name", 
            value=st.session_state["clone_name"], 
            label_visibility="collapsed"
        )
        st.session_state["clone_name"] = c_name
        
        st.markdown("### 🧑 あなたの名前 / Your Name")
        u_name = st.text_input(
            "User Name",
            value=st.session_state["user_name"],
            label_visibility="collapsed"
        )
        st.session_state["user_name"] = u_name
        
        st.markdown("---")
        st.markdown("### 🖼️ アイコン設定 / Avatar Settings")
        
        import PIL.Image
        import io
        
        def save_uploaded_avatar(uploaded_file, prefix):
            if uploaded_file is None:
                return None
            try:
                uploaded_file.seek(0)
                img = PIL.Image.open(uploaded_file)
                # RGBA等のモードがあれば変換
                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGBA')
                # Resize to common avatar size for performance
                img.thumbnail((256, 256), PIL.Image.Resampling.LANCZOS)
                
                avatars_dir = os.path.join(_DIR, "..", "data", "avatars")
                os.makedirs(avatars_dir, exist_ok=True)
                
                # Use a specific filename per type to avoid unneeded accummulation
                ext = uploaded_file.name.split('.')[-1]
                if ext.lower() not in ['png', 'jpg', 'jpeg']:
                    ext = 'png' # Default fallback
                
                file_path = os.path.join(avatars_dir, f"{prefix}_avatar.{ext}")
                img.save(file_path)
                return file_path
            except Exception as e:
                st.error(f"Failed to process image: {e}")
                return None
        
        def on_c_avatar_upload():
            if st.session_state.get("c_avatar_upload"):
                saved = save_uploaded_avatar(st.session_state["c_avatar_upload"], "clone")
                if saved:
                    st.session_state["clone_avatar"] = saved
                    # すぐに設定を永続化
                    save_settings(_get_all_settings())

        def on_u_avatar_upload():
            if st.session_state.get("u_avatar_upload"):
                saved = save_uploaded_avatar(st.session_state["u_avatar_upload"], "user")
                if saved:
                    st.session_state["user_avatar"] = saved
                    save_settings(_get_all_settings())
                    
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("#### Clone Avatar")
            if st.session_state["clone_avatar"] and os.path.exists(st.session_state["clone_avatar"]):
                st.image(st.session_state["clone_avatar"], width=80)
                if st.button("クリア / Clear", key="clear_c_avatar"):
                    st.session_state["clone_avatar"] = None
                    save_settings(_get_all_settings())
                    st.rerun()
            else:
                st.info("Default / デフォルト (🤖)")
            
            st.file_uploader("Upload Clone Avatar", type=["png", "jpg", "jpeg"], key="c_avatar_upload", label_visibility="collapsed", on_change=on_c_avatar_upload)
                
        with col2:
            st.markdown("#### User Avatar")
            if st.session_state["user_avatar"] and os.path.exists(st.session_state["user_avatar"]):
                st.image(st.session_state["user_avatar"], width=80)
                if st.button("クリア / Clear", key="clear_u_avatar"):
                    st.session_state["user_avatar"] = None
                    save_settings(_get_all_settings())
                    st.rerun()
            else:
                st.info("Default / デフォルト (🧑)")
                
            st.file_uploader("Upload User Avatar", type=["png", "jpg", "jpeg"], key="u_avatar_upload", label_visibility="collapsed", on_change=on_u_avatar_upload)
        
        st.markdown("---")
        st.markdown("### 🚓 パトロール設定 / Patrol Settings")
        
        p_interval = st.slider(
            "巡回間隔（時間） / Patrol Interval (hours)",
            min_value=1, max_value=24,
            value=st.session_state.get("patrol_interval_hours", 6)
        )
        st.session_state["patrol_interval_hours"] = p_interval
        
        p_auto = st.checkbox(
            "UI起動時に自動パトロール開始 / Auto-start on launch",
            value=st.session_state.get("patrol_auto_start", True)
        )
        st.session_state["patrol_auto_start"] = p_auto
        
        p_intensity = st.slider(
            "1回の巡回での最大調査数 / Topics per Run",
            min_value=1, max_value=50,
            value=st.session_state.get("patrol_max_topics", 10)
        )
        st.session_state["patrol_max_topics"] = p_intensity
        
        depth_options = {"1 - 指定ページのみ": 1, "2 - リンク先1階層まで": 2, "3 - リンク先2階層まで": 3}
        current_depth = st.session_state.get("patrol_crawl_depth", 1)
        depth_labels = list(depth_options.keys())
        depth_index = list(depth_options.values()).index(current_depth) if current_depth in depth_options.values() else 0
        p_depth_label = st.selectbox(
            "クロール深度 / Crawl Depth",
            depth_labels,
            index=depth_index
        )
        st.session_state["patrol_crawl_depth"] = depth_options[p_depth_label]
        
        st.markdown("---")
        st.markdown("### 📋 巡回サイト・トピック / Patrol Sites & Topics")
        st.caption("1行に1つのURLまたはキーワード。#で始まる行はコメント。")
        
        # patrol_sites.txt の内容を読み込む
        sites_content = ""
        try:
            if os.path.exists(PATROL_SITES_FILE):
                with open(PATROL_SITES_FILE, "r", encoding="utf-8") as f:
                    sites_content = f.read()
        except Exception:
            pass
        
        edited_sites = st.text_area(
            "Patrol Sites",
            value=sites_content,
            height=200,
            label_visibility="collapsed"
        )
        
        if st.button("適用 / Apply", use_container_width=True):
            # patrol_sites.txt を保存
            try:
                with open(PATROL_SITES_FILE, "w", encoding="utf-8") as f:
                    f.write(edited_sites)
            except Exception as e:
                st.error(f"巡回リストの保存に失敗: {e}")
                
            save_settings(_get_all_settings())
            st.rerun()

    # ----------------------------------------------------------------------
    # サイドバーUI構成
    # ----------------------------------------------------------------------
    st.markdown("🌐 **Language**")
    selected_lang = st.radio(
        "Language", 
        ["日本語", "English"], 
        horizontal=True, 
        index=0 if st.session_state.get("ui_lang", "日本語") == "日本語" else 1,
        label_visibility="collapsed"
    )
    
    # 言語が変更されたら保存してリロード
    if selected_lang != st.session_state["ui_lang"]:
        st.session_state["ui_lang"] = selected_lang
        save_settings(_get_all_settings())
        st.rerun()

    st.markdown("🧠 **AI Engine**")
    engine_options = [
        "Gemini 2.5 Flash", 
        "Gemini 2.5 Pro", 
        "Local Qwen3.5 (4B)", 
        "Local Gemma 4 (E2B)", 
        "Local Gemma 4 (E4B)"
    ]
    current_engine = st.session_state.get("ai_engine", "Gemini 2.5 Flash")
    if current_engine not in engine_options:
        # 古い設定 (BitNetなど) が残っていればデフォルトに戻す
        current_engine = "Local Gemma 4 (E2B)" if "gemma" in current_engine.lower() else "Gemini 2.5 Flash"
        st.session_state["ai_engine"] = current_engine

    selected_engine = st.selectbox(
        "AI Engine",
        engine_options,
        index=engine_options.index(current_engine),
        label_visibility="collapsed"
    )
    
    if selected_engine != st.session_state["ai_engine"]:
        st.session_state["ai_engine"] = selected_engine
        save_settings(_get_all_settings())
        st.rerun()

    t = UI_TEXT[st.session_state["ui_lang"]]
    
    if st.button("⚙️ " + ("設定 / Settings" if t == UI_TEXT["日本語"] else "Settings"), use_container_width=True):
        settings_modal()
        
    compact_divider()
    
    if st.button(t["btn_thread_list"], use_container_width=True):
        st.session_state["view_mode"] = "thread_list"
    compact_divider()

    sidebar_title(t["activity_monitor"])
    activity_placeholder = st.empty()
    if "last_activity" not in st.session_state:
        st.session_state["last_activity"] = "待機中 / Standby"
    activity_placeholder.info(st.session_state["last_activity"])
    
    sidebar_title(t["cost_tracker"])
    cost_placeholder = st.empty()
    if "last_cost" not in st.session_state:
        st.session_state["last_cost"] = ""
    if st.session_state["last_cost"]:
        cost_placeholder.markdown(f"```text\n{st.session_state['last_cost']}\n```")

    compact_divider()

    # 脳のステータス表示
    sidebar_title(t["brain_stats"])
    try:
        conn = get_connection()
        stats = get_brain_stats(conn)
        # 最近保存された知識を表示 (視覚的フィードバック強化)
        sidebar_title("最近の知識 / Recent")
        try:
            recent_rows = conn.execute(
                "SELECT id, title, created_at FROM knowledge ORDER BY created_at DESC LIMIT 5"
            ).fetchall()
            if recent_rows:
                for r in recent_rows:
                    with st.expander(f"{r['title'][:30]}...", expanded=False):
                        st.caption(f"ID: {r['id']} | {r['created_at']}")
                        if st.button(f"詳細 / View #{r['id']}", key=f"details_{r['id']}"):
                            st.session_state["query"] = r['title']
                            st.rerun()
            else:
                st.caption("知識がまだありません。")
        except Exception as e:
            st.error(f"Recent knowledge error: {e}")
            
        if st.button("脳をリフレッシュ / Refresh", key="refresh_brain_btn", use_container_width=True):
            st.rerun()
            
        # 頻出タグの表示 (Tag Cloud)
        top_tags = get_top_tags(conn)
        if top_tags:
            sidebar_title("頻出タグ / Top Tags")
            tag_html = ""
            for tag in top_tags[:15]:
                # タグをクリック可能にするためのリンク風スタイル
                tag_html += f'<span style="background-color: rgba(255, 75, 75, 0.1); border: 1px solid rgba(255, 75, 75, 0.3); border-radius: 4px; padding: 2px 6px; margin: 2px; font-size: 11px; color: #ff4b4b; cursor: pointer; display: inline-block;">#{tag["name"]}</span> '
            st.markdown(tag_html, unsafe_allow_html=True)
            if st.button("詳細を検索...", key="search_tags_btn", use_container_width=True):
                st.session_state["view_mode"] = "knowledge_library"
                st.rerun()

        conn.close()
    except Exception as e:
        st.error(f"Brain status error: {e}")

    compact_divider()
    
    # 3. ログビューアー
    sidebar_title("🤖 AI Activity Log")
    
    log_file = os.path.abspath(os.path.join(_DIR, "..", "data", "logs", "app_activity.log"))
    if os.path.exists(log_file):
        try:
            with open(log_file, "r", encoding="utf-8", errors="replace") as f:
                # 最後の15000バイト（約150行分）を表示
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - 15000))
                last_logs = f.read()
                
                lines = last_logs.splitlines()
                if size > 15000 and len(lines) > 1:
                    lines = lines[1:] # 最初の不完全な行を捨てる
                
                # AIのアクションプロセス（タイムスタンプ付き、エージェントコール、コスト情報等）のみを抽出
                clean_lines = []
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    # トレースバックや不要ログを除外するルール
                    if line.startswith("[2") or line.startswith("【") or line.startswith("---") or \
                       line.startswith("🧠") or line.startswith("📊") or line.startswith("└") or line.startswith("💡"):
                        clean_lines.append(line)
                
                # 最新が上に来るように逆順
                clean_lines.reverse()
                display_text = "\n".join(clean_lines[:25]) # 画面UI領域の都合で最新25件
                if not display_text:
                    display_text = "AIの活動待機中..."
                st.code(display_text, language="text")
        except Exception as e:
            st.caption(f"Log read error: {e}")
    else:
        st.caption("No log file found.")
    
    if st.button(t.get("log_refresh", "Refresh Log"), use_container_width=True):
        st.rerun()

    compact_divider()

    # クローラーステータス表示
    sidebar_title(t["active_crawlers"])
    if st.button(t["btn_refresh"]):
        pass # UI再描画トリガー
        
    try:
        statuses = get_all_status()
        if statuses:
            statuses = {jid: s for jid, s in statuses.items() if s.get("site") != "Initial sweep start" and s.get("title") != "Initial sweep start"}
            
        if not statuses:
            st.info(t["no_crawlers"])
        else:
            for jid, s in statuses.items():
                c_type_icon = "🚓" if s['type'] == 'patrol' else "🕸️"
                site = s['site'][:30] + "..." if len(s['site']) > 30 else s['site']
                
                status_icon = "🏃" if s['status'] == 'running' else "✅" if s['status'] == 'completed' else "❌"
                
                with st.expander(f"{status_icon} {c_type_icon} {site}", expanded=s['status'] == 'running'):
                    # 進捗と基本情報
                    if s['status'] == "running":
                        st.progress(s['crawled'] / s['total'] if s['total'] > 0 else 0)
                    
                    c1, c2 = st.columns(2)
                    with c1:
                        st.caption(f"📈 {s['crawled']} / {s['total']}")
                    with c2:
                        st.caption(f"💾 {s['data_bytes'] / 1024:.1f} KB")
                    
                    # 取得タグ (コンパクトに)
                    tag_list = s.get("tag_list", [])
                    if tag_list:
                        st.markdown(f"**🏷️ Tags:** <small>{', '.join(tag_list[:10])}{'...' if len(tag_list) > 10 else ''}</small>", unsafe_allow_html=True)
                    else:
                        st.caption("🏷️ Tags: 0")

                    # 直近の成果 (新機能)
                    findings = s.get("recent_findings", [])
                    if findings:
                        st.markdown("**🔍 Found:**")
                        for find in findings[:3]:
                            st.markdown(f"- <small>{find}</small>", unsafe_allow_html=True)
                        
                    updated = s.get('last_updated', '')
                    if updated:
                        try:
                            dt = datetime.fromisoformat(updated)
                            st.caption(f"🕒 {dt.strftime('%H:%M:%S')}")
                        except ValueError:
                            pass
                    
                    if s['status'] != "running":
                         if st.button(f"削除 / Remove", key=f"del_{jid}", use_container_width=True):
                             remove_status(jid)
                             st.rerun()
    except Exception as e:
        st.error(f"Crawler status error: {e}")

    compact_divider()
    
    # 新規クローラー・パトロール起動
    sidebar_title(t["start_crawler"])
    
    # 1. パトロール起動ボタン
    if st.button("🚓 パトロール開始 / Start Patrol", use_container_width=True):
        patrol_script = os.path.abspath(os.path.join(_DIR, "..", "core", "patrol.py"))
        project_root = os.path.abspath(os.path.join(_DIR, ".."))
        log_dir = os.path.join(project_root, "data", "logs")
        os.makedirs(log_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = os.path.join(log_dir, "app_activity.log")
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.Popen(
                    [get_python_executable(), "-u", patrol_script, "--once", "--ai-engine", st.session_state.get("ai_engine", "Gemini 2.5 Flash")],
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    cwd=project_root
                )
            st.success("自律パトロールをバックグラウンドで開始しました！ / Patrol started!")
        except Exception as e:
            st.error(f"起動に失敗しました / Failed to start: {e}")
            
    # 2. スクレイピング（指定URLクロール）
    with st.form("crawl_form", clear_on_submit=True):
        url_input = st.text_input(t["url_target"], placeholder=t["url_placeholder"])
        # 手動クロール用の独立した深度設定（session_stateで保持）
        if "manual_crawl_depth" not in st.session_state:
            st.session_state["manual_crawl_depth"] = st.session_state.get("patrol_crawl_depth", 1)
        
        # ai_engine_arg
        current_ai_engine = st.session_state.get("ai_engine", "Gemini 2.5 Flash")
            
        manual_depth = st.slider(
            "クロール深度 / Depth",
            min_value=1, max_value=3,
            key="manual_crawl_depth",
            help="1=現在のページのみ, 2=リンク先まで, 3=さらにその先まで探索します"
        )
        submitted = st.form_submit_button("🕸️ " + t["btn_start_crawl"])
        if submitted and url_input:
            if url_input.startswith("http"):
                script_path = os.path.abspath(os.path.join(_DIR, "..", "tools", "scrape_ideas.py"))
                project_root = os.path.abspath(os.path.join(_DIR, ".."))
                log_dir = os.path.join(project_root, "data", "logs")
                os.makedirs(log_dir, exist_ok=True)
                log_file = os.path.join(log_dir, "app_activity.log")
                try:
                    with open(log_file, "a", encoding="utf-8") as f:
                        subprocess.Popen(
                            [get_python_executable(), "-u", script_path, url_input, str(manual_depth), current_ai_engine],
                            stdout=f,
                            stderr=subprocess.STDOUT,
                            cwd=project_root
                        )
                    st.success(f"✅ {t['start_success']}\n\nサイドバーの「最近の知識」または `/ideas` コマンドで結果を確認してください。")
                except Exception as e:
                    st.error(t["start_failed"].format(e))
            else:
                st.warning(t["url_warning"])

    # Version and Release Date display at the bottom of the sidebar
    compact_divider()
    st.caption(f"🚀 Version: {VERSION}")
    st.caption(f"📅 Released: {RELEASE_DATE}")

# ----------------------------------------------------------------------
# セッション状態の初期化
# ----------------------------------------------------------------------

# パトロール自動起動（UI初回ロード時に1回だけ）
if "patrol_worker_started" not in st.session_state:
    st.session_state["patrol_worker_started"] = False

if not st.session_state["patrol_worker_started"]:
    try:
        loaded_s = load_settings()
        if loaded_s.get("patrol_auto_start", True):
            patrol_script = os.path.abspath(os.path.join(_DIR, "..", "core", "patrol.py"))
            project_root = os.path.abspath(os.path.join(_DIR, ".."))
            interval = loaded_s.get("patrol_interval_hours", 6)
            log_dir = os.path.join(project_root, "data", "logs")
            os.makedirs(log_dir, exist_ok=True)
            log_file = os.path.join(log_dir, "app_activity.log")
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.Popen(
                    [get_python_executable(), "-u", patrol_script, "--ai-engine", loaded_s.get("ai_engine", "Gemini 2.5 Flash")],  # APScheduler モードで常駐
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    cwd=project_root
                )
            st.session_state["patrol_worker_started"] = True
    except Exception:
        pass

if "view_mode" not in st.session_state:
    st.session_state["view_mode"] = "chat"
    
if "ui_lang" not in st.session_state:
    st.session_state["ui_lang"] = "日本語"
if "clone_name" not in st.session_state:
    st.session_state["clone_name"] = "佐藤"
if "user_name" not in st.session_state:
    st.session_state["user_name"] = "ユーザー"
if "clone_avatar" not in st.session_state:
    st.session_state["clone_avatar"] = None
if "user_avatar" not in st.session_state:
    st.session_state["user_avatar"] = None
if "ai_engine" not in st.session_state:
    st.session_state["ai_engine"] = "Gemini 2.5 Flash"

if "messages" not in st.session_state:
    st.session_state["messages"] = [
        {"role": "assistant", "content": "HELLO_MSG_PLACEHOLDER"}
    ]

# ----------------------------------------------------------------------
# メイン画面ルーティング
# ----------------------------------------------------------------------
t = UI_TEXT[st.session_state["ui_lang"]]

if st.session_state["view_mode"] == "thread_list":
    st.title(t["thread_list_title"])
    if st.button(t["back_to_chat"]):
        st.session_state["view_mode"] = "chat"
        st.rerun()
        
    threads = thread_db.get_all_threads()
    if not threads:
        st.info(t["no_threads"])
    else:
        for th in threads:
            dt_str = th["created_at"]
            with st.expander(f"💬 {th['title']} ... ({dt_str})"):
                st.write(f"**要約 / Summary:**\n{th['summary']}")
                if st.button("🔄 復元 / Restore", key=f"restore_{th['id']}"):
                    st.session_state.messages = th["messages"]
                    st.session_state["view_mode"] = "chat"
                    st.rerun()

elif st.session_state["view_mode"] == "chat":
    # ----------------------------------------------------------------------
    # メイン画面（タブ構造）
    # ----------------------------------------------------------------------
    st.title(t["title"].format(st.session_state["clone_name"]))
    
    # トピックからのディープリサーチ待機アクション (タブの外に出して常に最上部に表示)
    pending = st.session_state.get("pending_research")
    if pending:
        import re
        pr_title = pending.get("title", "") if isinstance(pending, dict) else pending
        pr_summary = pending.get("summary", "") if isinstance(pending, dict) else ""
        
        with st.status(f"🚀 「{pr_title}」のDeepResearch準備完了", expanded=True):
            st.write(f"このトピックについて詳細な調査を開始しますか？")
            col_a, col_b = st.columns([1, 1])
            with col_a:
                if st.button("▶️ 調査を実行", use_container_width=True, type="primary"):
                    # タグ抽出
                    tags_match = re.search(r'\*{0,2}タグ\*{0,2}[:：]\s*(.*?)(?:\n|$)', pr_summary)
                    tags_str = tags_match.group(1) if tags_match else ""
                    
                    if tags_str:
                        st.session_state["force_prompt"] = f"Agent-Reachを使って、以下のキーワードについて徹底的にディープリサーチして詳細を教えてください。\n対象キーワード: {tags_str}"
                    else:
                        st.session_state["force_prompt"] = f"Agent-Reachを使って、「{pr_title}」について徹底的にディープリサーチして詳細を教えてください。"
                    
                    st.session_state["pending_research"] = None
                    st.rerun()
            with col_b:
                if st.button("キャンセル", use_container_width=True):
                    st.session_state["pending_research"] = None
                    st.rerun()

    tab_chat, tab_news = st.tabs(["💬 チャット", "📰 最新トピック＆ニュース"])

    with tab_chat:
        # これまでの会話履歴を表示
        for msg in st.session_state.messages:
            avatar = st.session_state["clone_avatar"] if msg["role"] == "assistant" else st.session_state["user_avatar"]
            
            with st.chat_message(msg["role"], avatar=avatar):
                if msg["content"] == "HELLO_MSG_PLACEHOLDER":
                    st.markdown(t["hello_msg"].format(st.session_state["clone_name"]))
                else:
                    st.markdown(msg["content"])

        # force_prompt（ボタン等からの強制入力）があればそちらを優先、なければchat_input
        prompt = st.session_state.get("force_prompt")
        user_input = st.chat_input(t["chat_placeholder"].format(st.session_state["clone_name"]))
        if user_input:
            prompt = user_input
            
        if prompt:
            # force_prompt を消費
            st.session_state["force_prompt"] = None
            
            # ユーザーの入力を画面に表示
            with st.chat_message("user", avatar=st.session_state["user_avatar"]):
                st.markdown(prompt)
            
            # 履歴に追加
            st.session_state.messages.append({"role": "user", "content": prompt})
            
            # クローンからの応答を生成・表示
            with st.chat_message("assistant", avatar=st.session_state["clone_avatar"]):
                with st.spinner(t["spinner_msg"]):
                    try:
                        # orchestratorのステータスコールバック
                        def status_update(msg: str):
                            st.session_state["last_activity"] = msg
                            activity_placeholder.info(msg)

                        # Orchestratorを呼び出す
                        import orchestrator
                        response_text, tracker = orchestrator.run(
                            prompt, 
                            response_language=st.session_state["ui_lang"], 
                            status_callback=status_update,
                            clone_name=st.session_state["clone_name"],
                            user_name=st.session_state["user_name"],
                            ai_engine=st.session_state["ai_engine"]
                        )
                        
                        # サイドバーの完了更新
                        completed_msg = "✅ 推論完了" if st.session_state["ui_lang"] == "日本語" else "✅ Inference Complete"
                        st.session_state["last_activity"] = completed_msg
                        activity_placeholder.success(completed_msg)
                        
                        st.session_state["last_cost"] = tracker.summary(st.session_state["ui_lang"])
                        cost_placeholder.markdown(f"```text\n{st.session_state['last_cost']}\n```")
                        
                        # チャット画面には応答文章のみ表示
                        final_text = response_text
                        
                        st.markdown(final_text)
                        st.session_state.messages.append({"role": "assistant", "content": final_text})
                    except Exception as e:
                        error_msg = t["error_msg"].format(e)
                        st.error(error_msg)
                        st.session_state.messages.append({"role": "assistant", "content": error_msg})

    with tab_news:
        st.markdown('<h2 style="color:#ff4b4b;">📡 収集済みインテリジェンス</h2>', unsafe_allow_html=True)
        st.caption("Agent-Reach (X/Reddit) が自律収集した最新のインテリジェンスです。")
        
        try:
            conn = get_connection()
            # trend_score と impact を取得に含める
            topics = conn.execute("""
                SELECT id, title, summary, trend_score, impact, created_at, source 
                FROM knowledge 
                WHERE source = 'trend_topic' 
                ORDER BY created_at DESC LIMIT 20
            """).fetchall()
            
            if not topics:
                st.info("現在、収集済みの最新トピックはありません。パトロールが走るのをお待ちください。")
            else:
                for row in topics:
                    # トレンドに応じたバッジ
                    trend_val = row['trend_score'] or 0
                    badge_class = "badge-hot" if trend_val > 70 else "badge-intel" if trend_val > 40 else "badge-new"
                    badge_label = "🔥 HOT" if trend_val > 70 else "📈 TREND" if trend_val > 40 else "🆕 NEW"
                    
                    # インパクト解析の表示判定
                    impact_html = ""
                    if row['impact'] and "分析中" not in row['impact']:
                        impact_html = f"""
                        <div style="background: rgba(255,100,100,0.08); border-left: 3px solid #ff4b4b; padding: 8px 12px; margin-bottom: 12px; border-radius: 4px;">
                            <strong style="color: #ff4b4b; font-size: 0.75rem; text-transform: uppercase;">💥 インパクト解析</strong><br>
                            <span style="font-size: 0.85rem; color: #ddd;">{row['impact']}</span>
                        </div>
                        """
                    
                    with st.container():
                        st.markdown(f"""
                            <div class="discovery-card">
                                <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                                    <div>
                                        <span class="metric-badge {badge_class}">{badge_label} {trend_val}%</span>
                                        <span style="font-size: 11px; color: #777;">{row['created_at']}</span>
                                    </div>
                                    <span style="font-size: 10px; background: rgba(255,255,255,0.05); padding: 1px 5px; border-radius: 3px; color: #888;">{row['source']}</span>
                                </div>
                                <h3>{row['title']}</h3>
                                {impact_html}
                                <div style="font-size: 0.9rem; color: #aaa; line-height: 1.5; margin-bottom: 15px;">
                                    {row['summary']}
                                </div>
                            </div>
                        """, unsafe_allow_html=True)
                        
                        col_btn, _ = st.columns([2, 3])
                        with col_btn:
                            if st.button(f"🔍 徹底調査を開始", key=f"topic_search_{row['id']}", use_container_width=True):
                                st.session_state["pending_research"] = {
                                    "title": row['title'],
                                    "summary": row['summary']
                                }
                                # 視覚的フィードバック
                                st.toast("調査の準備をしています...", icon="🚀")
                                st.rerun()
                        st.markdown("<div style='margin-bottom: 25px;'></div>", unsafe_allow_html=True)
            conn.close()
        except Exception as e:
            st.error(f"トピックのロードエラー: {e}")

    # メッセージが複数（ユーザーの質問が含まれる）ある場合はボタン群を表示
    if len(st.session_state.messages) > 1:
        st.markdown("<br>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 1, 1])
        
        with col1:
            st.button(t["lbl_continue"], use_container_width=True, disabled=True)
                
        with col2:
            if st.button("✨ " + t["lbl_new"], use_container_width=True):
                st.session_state.messages = [
                    {"role": "assistant", "content": "HELLO_MSG_PLACEHOLDER"}
                ]
                st.rerun()
                
            if st.button(t["btn_knowledge_lib"], use_container_width=True):
                st.session_state["view_mode"] = "knowledge_library"
                st.rerun()
                        
        with col3:
            if st.button(t["btn_save_thread"], use_container_width=True):
                with st.spinner("思考抽出中... / Extracting..."):
                    import orchestrator
                    success = orchestrator.process_and_save_thread(st.session_state.messages)
                    if success:
                        st.success(t["saved_success"])
                        st.session_state.messages = [
                            {"role": "assistant", "content": "HELLO_MSG_PLACEHOLDER"}
                        ]
                        import time
                        time.sleep(1.5)
                        st.rerun()
                    else:
                        st.error(t["saved_failed"].format("DB Error"))
                        
elif st.session_state["view_mode"] == "knowledge_library":
    st.title(t["lib_title"])
    if st.button(t["lib_back"]):
        st.session_state["view_mode"] = "chat"
        st.rerun()
    
    # 検索クエリの初期値（タグフィルタ等のため）
    if "lib_search_q" not in st.session_state:
        st.session_state["lib_search_q"] = ""
        
    search_q = st.text_input("Search", value=st.session_state["lib_search_q"], placeholder=t["lib_search_placeholder"], label_visibility="collapsed")
    st.session_state["lib_search_q"] = search_q
    
    try:
        conn = get_connection()
        results = brain_search(conn, search_q, limit=20) if search_q else brain_search(conn, "", limit=20)
        
        if not results:
            st.info(t["lib_no_results"])
        else:
            for r in results:
                with st.expander(f"📄 {r['title']} ({r['source']})"):
                    st.markdown(f"**{t['lib_source']}** `{r['source']}` | **{t['lib_created']}** `{r['created_at']}`")
                    
                    # タグを表示
                    tags = r.get("tags", [])
                    if tags:
                        tag_str = ""
                        for tag in tags:
                            tag_str += f'<span style="background-color: rgba(128, 128, 128, 0.1); border-radius: 4px; padding: 1px 6px; margin-right: 4px; font-size: 12px; border: 1px solid rgba(128, 128, 128, 0.3);">{tag}</span>'
                        st.markdown(f"**{t['lib_tags']}** {tag_str}", unsafe_allow_html=True)
                    
                    st.info(r['summary'])
                    
                    col_a, col_b = st.columns(2)
                    with col_a:
                        if st.button(f"チャットで深掘り #{r['id']}", key=f"lib_btn_{r['id']}", use_container_width=True):
                            st.session_state["query"] = r['title']
                            st.session_state["view_mode"] = "chat"
                            st.rerun()
                    with col_b:
                        if st.button(f"タグで絞り込み", key=f"filter_btn_{r['id']}", use_container_width=True):
                            if tags:
                                st.session_state["lib_search_q"] = tags[0]
                                st.rerun()
        conn.close()
    except Exception as e:
        st.error(f"Library error: {e}")
# End of knowledge_library block

# 画面下部への自動スクロール用ハック
    st.markdown(
        """
        <script>
            var body = window.parent.document.querySelector(".main");
            body.scrollTop = body.scrollHeight;
        </script>
        <div id="page-bottom"></div>
        """,
        unsafe_allow_html=True
    )
