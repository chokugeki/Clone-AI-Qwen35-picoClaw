import subprocess
import re
import time
import sys
import os
import json
import copy

# core/brain.py をインポート
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brain import (get_context_for, store as brain_store, init_db,
                    get_connection, register_interest, NO_KNOWLEDGE_MSG,
                    check_brain_cache)
from web_utils import crawl_urls

# Direct LLM Fallback (google.genai) のインポート
try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

# ==============================================================================
# 定数
# ==============================================================================

CONTAINER_NAME = "sato-openclaw-core"
AGENT_PROMPTS = {
    "ga":         "/app/agents/ga/IDENTITY.md",
    "management": "/app/agents/management/IDENTITY.md",
    "research":   "/app/agents/research/IDENTITY.md",
    "planning":   "/app/agents/planning/IDENTITY.md",
}

# ガードレール定数
MAX_LLM_CALLS = 4          # 1リクエストあたりの最大LLM呼び出し回数
MAX_OUTPUT_CHARS = 8000     # 各エージェント出力の最大文字数
LLM_CALL_TIMEOUT = 300     # 延長: ローカル強推論(Qwen3.5 4B)の日本語処理時間に対応

# ==============================================================================
# 意図分類器
# ==============================================================================

# 意図分類に使う入力文字数の上限（長文本体をregexに通さない）
_CLASSIFY_MAX_CHARS = 500

DEEP_REASONING_PATTERNS = [
    r'とは', r'って何', r'ってな[にん]', r'は何[でか]', r'はな[にん][でか]',
    r'いつ.{0,10}[？\?]', r'なぜ', r'どう[やし]', r'どのよう', r'[？\?]$',
    r'教えて', r'説明', r'について', r'発表', r'リリース', r'登場',
    r'出た[よ。！]', r'出ました', r'どう思[いう]', r'影響', r'比較',
    r'違い', r'メリット', r'デメリット', r'使える', r'乗り換え',
    r'アップデート', r'トレンド', r'性能', r'コスト', r'料金',
    r'予測', r'可能性', r'将来', r'今後', r'調査', r'紹介',
    r'知りたい', r'まとめ', r'一覧', r'リスト', r'どれ', r'何が',
    r'要約', r'箇条書き', r'見て', r'読んで', r'https?://'
]

ACTIVE_SEARCH_PATTERNS = [
    r'今調べて', r'調べて', r'検索して', r'検索', r'最新情報を教えて',
    r'深掘りして', r'ググって', r'[Ww][Ee][Bb]で', r'ネットで'
]

def _classify_text(user_input: str) -> str:
    """意図分類用にテキストを先頭部分に切り詰める。
    ユーザーの指示（要約して等）は冒頭にあるため、長文の本文部分をregexに通す必要がない。"""
    return user_input[:_CLASSIFY_MAX_CHARS]

def needs_deep_reasoning(user_input: str) -> bool:
    text = _classify_text(user_input)
    for pattern in DEEP_REASONING_PATTERNS:
        if re.search(pattern, text): return True
    return False

def needs_active_search(user_input: str) -> bool:
    text = _classify_text(user_input)
    for pattern in ACTIVE_SEARCH_PATTERNS:
        if re.search(pattern, text): return True
    return False

# ==============================================================================
# コスト追跡
# ==============================================================================

class CostTracker:
    def __init__(self, ai_engine: str = "Gemini 2.5 Flash"):
        self.calls = []
        self.start_time = time.time()
        self.ai_engine = ai_engine
    
    def record(self, agent_name: str, input_chars: int, output_chars: int, duration: float, model_name: str = ""):
        self.calls.append({
            "agent": agent_name,
            "input_chars": input_chars,
            "output_chars": output_chars,
            "duration_sec": round(duration, 1),
            "model_name": model_name or self.ai_engine
        })
    
    def summary(self, response_language: str = "日本語") -> str:
        total_time = round(time.time() - self.start_time, 1)
        total_input = sum(c["input_chars"] for c in self.calls)
        total_output = sum(c["output_chars"] for c in self.calls)
        
        lines = [f"📊 コスト概算 | LLM呼出: {len(self.calls)}回\n   合計時間: {total_time}秒"]
        for c in self.calls:
            model_info = f" ({c['model_name']})" if c.get('model_name') else ""
            lines.append(f"   └ {c['agent']}{model_info}: 入力{c['input_chars']} → 出力{c['output_chars']} ({c['duration_sec']}秒)")
        return "\n".join(lines)

# ==============================================================================
# OpenClaw 呼び出し・設定
# ==============================================================================

# OpenClaw 0.3.x の期待する models.providers スキーマに合わせる
# 未定義モデルのデフォルト contextWindow (200,000) を上書きするため明示が必要
# --- OpenClaw 統合設定 (全エンジン統合版) ---
OPENCLAW_BASE_CONFIG = {
    "tools": {},
    "agents": { "defaults": { "workspace": "/app/data", "model": "google/gemini-2.5-flash" } },
    "models": {
        "providers": {
            "google": {
                "api": "google-generative-ai",
                "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
                "apiKey": "",
                "models": [
                    { "id": "gemini-2.5-flash", "name": "Gemini 2.5 Flash", "contextWindow": 1048576 },
                    { "id": "gemini-2.5-pro", "name": "Gemini 2.5 Pro", "contextWindow": 2097152 }
                ]
            },
            "ollama": {
                "api": "ollama",
                "baseUrl": "http://host.docker.internal:11434",
                "models": [
                    { 
                        "id": "qwen3.5:4b", 
                        "name": "Qwen 3.5 4B",
                        "contextWindow": 32768,
                        "maxTokens": 4096
                    }
                ]
            },
            "openai": {
                "api": "openai-completions",
                "baseUrl": "http://bitnet-server:8080/v1",
                "apiKey": "not-needed",
                "models": [
                    { 
                        "id": "/code/models/BitNet-b1.58-2B-4T/ggml-model-i2_s.gguf", 
                        "name": "BitNet 2B",
                        "contextWindow": 32768,
                        "maxTokens": 1024
                    }
                ]
            }
        }
    },
    "gateway": {
        "mode": "local",
        "auth": {
            "token": "sato-secret-token"
        }
    },
    "channels": {
        "telegram": {
            "enabled": False
        }
    }
}

_LAST_APPLIED_ENGINE = None

def _apply_engine_config(ai_engine: str):
    global _LAST_APPLIED_ENGINE
    if ai_engine == _LAST_APPLIED_ENGINE:
        return
        
    is_local = "Local" in ai_engine

    def get_ollama_model(engine_name: str) -> str:
        if "Gemma 4 (E2B)" in engine_name: return "gemma4:e2b"
        if "Gemma 4 (E4B)" in engine_name: return "gemma4:e4b"
        return "qwen3.5:4b"
    
    final_config = copy.deepcopy(OPENCLAW_BASE_CONFIG)
    
    if is_local: 
        final_config["agents"]["defaults"]["model"] = f"ollama/{get_ollama_model(ai_engine)}"
    else:
        if "Pro" in ai_engine: final_config["agents"]["defaults"]["model"] = "google/gemini-2.5-pro"
        else: final_config["agents"]["defaults"]["model"] = "google/gemini-2.5-flash"
    
    # APIキーの取得と設定同期
    api_key = os.getenv("GLOBAL_API_KEY", "")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.abspath(os.path.join(base_dir, "..", "config", "global.env"))
    
    if not api_key and os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    if "GLOBAL_API_KEY=" in line:
                        api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                        os.environ["GLOBAL_API_KEY"] = api_key
                        break
        except: pass

    if api_key:
        final_config["models"]["providers"]["google"]["apiKey"] = api_key
        if GENAI_AVAILABLE:
            genai.configure(api_key=api_key)
            

    
    config_json = json.dumps(final_config, indent=2)
    # 組織のルートの config/config.json に書き出す (ホスト側)
    host_config_path = os.path.abspath(os.path.join(base_dir, "..", "config", "config.json"))
    
    try:
        with open(host_config_path, "w", encoding="utf-8") as f:
            f.write(config_json)
        
        # WSL環境下でのパス解決
        target_path = host_config_path
        if host_config_path.startswith("/mnt/"):
            try:
                wsl_res = subprocess.run(["wslpath", "-w", host_config_path], capture_output=True, text=True, timeout=5)
                if wsl_res.returncode == 0:
                    target_path = wsl_res.stdout.strip()
            except: pass

        # Permissionエラー対策として、root権限でコンテナ内のディレクトリに置換コピーする
        # (WSLから直接Windowsのdocker.exeにstdinを流し込むとファイルが空になる問題の回避)
        cp_cmd = ["docker.exe", "exec", "-u", "root", CONTAINER_NAME, "sh", "-c", "cp /app/config/config.json /home/node/.openclaw/openclaw.json"]
        cp_res = subprocess.run(cp_cmd, capture_output=True, text=True, timeout=10)
        
        if cp_res.returncode != 0:
            print(f"DEBUG: Config sync failed: {cp_res.stderr}")
        else:
            print(f"DEBUG: Config hot-reloaded to {CONTAINER_NAME} (Engine: {ai_engine})")
            _LAST_APPLIED_ENGINE = ai_engine
    except Exception as e: 
        print(f"設定同期エラー: {e}")

def _is_local_engine(ai_engine: str) -> bool:
    """ローカルOllama系エンジンかどうかを判定"""
    return "Local" in ai_engine

def _is_gemini_engine(ai_engine: str) -> bool:
    """Gemini系エンジンかどうかを判定"""
    return "Gemini" in ai_engine or "gemini" in ai_engine

def _load_identity_prompt() -> str:
    """IDENTITY.md をシステムプロンプトとして読み込む"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    identity_path = os.path.join(base_dir, "data", "IDENTITY.md")
    try:
        with open(identity_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""

def _resolve_ollama_url() -> str:
    """
    Ollama APIのURLを自動検出する。
    - まず localhost:11434 を試す（Windows/Linux直接実行時）
    - 失敗した場合、WSL2環境ではゲートウェイIP経由で Windows ホストに接続
    結果はキャッシュされ、プロセス中は再検出しない。
    """
    import urllib.request
    import urllib.error
    
    # キャッシュチェック
    if hasattr(_resolve_ollama_url, "_cached"):
        return _resolve_ollama_url._cached
    
    candidates = ["http://localhost:11434"]
    
    # WSL2検出: ゲートウェイIPを取得
    try:
        with open("/proc/version", "r") as f:
            if "microsoft" in f.read().lower():
                # WSL2環境 → default gateway = Windows ホストIP
                import subprocess as _sp
                result = _sp.run(["ip", "route", "show", "default"], capture_output=True, text=True, timeout=3)
                if result.returncode == 0:
                    parts = result.stdout.strip().split()
                    if "via" in parts:
                        gw_ip = parts[parts.index("via") + 1]
                        candidates.append(f"http://{gw_ip}:11434")
    except Exception:
        pass
    
    for base_url in candidates:
        try:
            req = urllib.request.Request(f"{base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status == 200:
                    _resolve_ollama_url._cached = base_url
                    print(f"DEBUG: Ollama discovered at {base_url}")
                    return base_url
        except Exception:
            continue
    
    # どちらもダメならlocalhostをデフォルトとして返す（エラーは呼び出し元で処理）
    _resolve_ollama_url._cached = candidates[0]
    return candidates[0]


def _call_ollama_direct(message: str, model: str = "qwen3.5:4b", system_prompt: str = "") -> str:
    """Ollama REST API を直接呼び出してローカルLLMで推論する。
    Qwen3.5はThinkingモデルのため、思考内容(thinking)と回答(content)を両方処理する。
    WSL2環境の場合は自動でWindowsホスト経由のURLに切り替わる。
    """
    import urllib.request
    import urllib.error
    
    ollama_base = _resolve_ollama_url()
    OLLAMA_URL = f"{ollama_base}/api/chat"
    
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": message})
    
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "num_predict": 8192,
            "temperature": 0.7,
        }
    }).encode("utf-8")
    
    try:
        req = urllib.request.Request(
            OLLAMA_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=LLM_CALL_TIMEOUT) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            msg = result.get("message", {})
            content = msg.get("content", "").strip()
            thinking = msg.get("thinking", "").strip()
            
            # Qwen3.5 Thinking Model: contentが最終回答、thinkingが過程
            if content:
                return content
            elif thinking:
                # 思考だけで終わった場合 (トークン上限等)、思考内容を整形して返す
                return f"🤔 **(思考プロセス)**\n\n{thinking}"
            else:
                return "[Ollama: 応答なし]"
    except urllib.error.URLError as e:
        return f"[Ollamaエラー] サーバーに接続できません ({ollama_base})。Ollamaが起動しているか確認してください。詳細: {e}"
    except Exception as e:
        return f"[Ollamaエラー] {e}"


def direct_llm_call(message: str, ai_engine: str = "Gemini 2.5 Flash") -> str:
    """
    OpenClaw を介さず直接 LLM API を呼び出すフォールバック。
    選択されたエンジンに応じて Gemini API または Ollama API を使い分ける。
    """
    identity_prompt = _load_identity_prompt()
    
    # --- Ollama系 ---
    if _is_local_engine(ai_engine):
        model_name = "qwen3.5:4b"
        if "Gemma 4 (E2B)" in ai_engine: model_name = "gemma4:e2b"
        elif "Gemma 4 (E4B)" in ai_engine: model_name = "gemma4:e4b"
        print(f"DEBUG: Direct fallback → Ollama ({model_name})")
        return _call_ollama_direct(message, model=model_name, system_prompt=identity_prompt)
    
    # --- Gemini 系 (デフォルト) ---
    if not GENAI_AVAILABLE:
        return "[エラー] google-genai がインストールされていません。"
    
    try:
        gemini_model = "gemini-2.5-flash"
        if "pro" in ai_engine.lower():
            gemini_model = "gemini-2.5-pro"
        
        print(f"DEBUG: Direct fallback → Gemini ({gemini_model})")
        
        client = genai.Client()
        response = client.models.generate_content(
            model=gemini_model,
            contents=message,
            config=types.GenerateContentConfig(
                system_instruction=identity_prompt if identity_prompt else None
            )
        )
        return response.text
    except Exception as e:
        return f"[フォールバック・エラー] {e}"

def call_agent(agent_name: str, message: str, tracker: CostTracker, ai_engine: str = "Gemini 2.5 Flash", tools: list = None) -> str:
    # 不要コード削除: BitNetに関するエラー分岐を撤去
    prompt_path = AGENT_PROMPTS.get(agent_name)
    if not prompt_path: return f"[エラー] 未知のエージェント: {agent_name}"
    
    # ツールフラグが渡された場合、構成を強制リロードさせるためにエンジンキャッシュをクリア
    global _LAST_APPLIED_ENGINE
    if tools:
        _LAST_APPLIED_ENGINE = None
        
    start = time.time()
    _apply_engine_config(ai_engine)
    
    # 長文対応: re.sub は長大テキストで "Expression tree is too large" を起こすためstr操作で代替
    sanitized_message = message.replace('\n', ' ').strip()
    # 連続空白の縮約（正規表現を使わない）
    while '  ' in sanitized_message:
        sanitized_message = sanitized_message.replace('  ', ' ')
    sanitized_message = sanitized_message.encode('utf-8', errors='replace').decode('utf-8')

    # フォールバック時のモデル表示名を決定
    fallback_model_name = "Local-Direct" if _is_local_engine(ai_engine) else "Gemini-Direct"

    print(f"--- [{agent_name}] LLM Call Start (Engine: {ai_engine}, Timeout: {LLM_CALL_TIMEOUT}s) ---")
    try:
        # OpenClawは /app/data にある IDENTITY.md を自動でシステムプロンプトとして読み込むため、
        # Python側でわざわざファイルからテキストを読んで結合する必要はありません。
        combined_message = f"{sanitized_message}"

        api_key = os.getenv("GLOBAL_API_KEY", "")
        
        # WSL/Windows間のパイプ問題やパス解決を回避するため、
        # コンテナと共有されているディレクトリ (host: ./data -> container: /app/data) を利用する
        import uuid
        msg_id = str(uuid.uuid4())[:8]
        
        # 現在のファイル(orchestrator.py)の親の親ディレクトリが multi-agent-AI
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        prompts_dir = os.path.join(base_dir, "data", "temp_prompts")
        os.makedirs(prompts_dir, exist_ok=True)
        
        host_prompt_path = os.path.join(prompts_dir, f"{msg_id}.txt")
        container_prompt_path = f"/app/data/temp_prompts/{msg_id}.txt"
        
        try:
            with open(host_prompt_path, "w", encoding="utf-8") as f:
                f.write(combined_message)
                
            docker_exec_cmd = [
                "docker.exe", "exec", "-e", f"GEMINI_API_KEY={api_key}", "-e", f"GLOBAL_API_KEY={api_key}",
                "-e", "OPENCLAW_GATEWAY_TOKEN=sato-secret-token",
                CONTAINER_NAME, "sh", "-c", f'openclaw agent --json --local --to internal --session-id sato-chat -m "$(cat {container_prompt_path})"'
            ]
            
            result = subprocess.run(docker_exec_cmd, capture_output=True, text=True, timeout=LLM_CALL_TIMEOUT, encoding='utf-8', errors='replace')
            duration = time.time() - start
            
            # クリーンアップ
            if os.path.exists(host_prompt_path): os.remove(host_prompt_path)
            
            # ハング対策: 空のレスポンスや実行エラー時はフォールバック
            if result.returncode != 0 or not result.stdout.strip():
                print(f"DEBUG: Agent call failed (RC: {result.returncode}), stderr: {result.stderr.strip()[:500]}")
                print(f"DEBUG: attempting direct fallback ({fallback_model_name})...")
                response = direct_llm_call(message, ai_engine=ai_engine)
                tracker.record(agent_name + "_fallback", len(message), len(response), time.time() - start, model_name=fallback_model_name)
                return response
            
        except Exception as e:
            print(f"DEBUG: Exception in call_agent: {e}, attempting direct fallback ({fallback_model_name})...")
            response = direct_llm_call(message, ai_engine=ai_engine)
            tracker.record(agent_name + "_fallback", len(message), len(response), time.time() - start, model_name=fallback_model_name)
            return response
        
        raw_output = result.stdout.strip()
        try:
            # 診断ログ(compaction-safeguard等)をバイパスしJSONのみ抽出
            # 文字列全体から最初の '{' と最後の '}' を探して抽出する
            start_idx = raw_output.find("{")
            end_idx = raw_output.rfind("}")
            if start_idx == -1 or end_idx == -1:
                raise ValueError("JSON not found in output")
            
            json_str = raw_output[start_idx : end_idx + 1]
            data = json.loads(json_str)
            
            payloads = data.get("payloads", [])
            if payloads and isinstance(payloads, list):
                parsed_output = payloads[0].get("text", "")
            else:
                parsed_output = data.get("reply", "")
        except Exception as e:
            # JSONパース失敗時のフォールバック
            print(f"DEBUG: JSON parse error: {e}, using raw format")
            parsed_output = raw_output.split("🦞 ")[-1].strip() if "🦞 " in raw_output else raw_output
            
        response = parsed_output[:MAX_OUTPUT_CHARS]
        
        tracker.record(agent_name, len(message), len(response), duration, model_name=ai_engine)
        if "Local" in ai_engine or "Qwen" in ai_engine: time.sleep(3)
        return response
    except subprocess.TimeoutExpired:
        tracker.record(agent_name, len(message), 0, time.time() - start, model_name=ai_engine)
        return f"[タイムアウト] {agent_name}: {LLM_CALL_TIMEOUT}秒以内に応答なし"

# ==============================================================================
# Web検索・補助機能
# ==============================================================================

def fallback_web_search(query: str) -> str:
    # 長文対応: Web検索には先頭200文字のみ使用（本文全体を送る必要はない）
    short_query = query[:200]
    search_query = re.sub(r'https?://[^\s,]+', '', short_query).strip() or short_query
    import urllib.request, urllib.parse
    from html.parser import HTMLParser
    class DDGParser(HTMLParser):
        def __init__(self): super().__init__(); self.results = []; self._in_snippet = False; self._current_text = ""
        def handle_starttag(self, tag, attrs): 
            if tag == "td" and dict(attrs).get("class") == "result-snippet": self._in_snippet = True; self._current_text = ""
        def handle_endtag(self, tag):
            if tag == "td" and self._in_snippet: self._in_snippet = False; self.results.append(self._current_text.strip())
        def handle_data(self, data):
            if self._in_snippet: self._current_text += data
    try:
        encoded_query = urllib.parse.urlencode({"q": search_query}).encode("utf-8")
        req = urllib.request.Request("https://lite.duckduckgo.com/lite/", data=encoded_query, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            parser = DDGParser(); parser.feed(resp.read().decode("utf-8", errors="replace"))
        return "\n".join(f"- {res}" for res in parser.results[:5]) or "[検索結果なし]"
    except Exception as e: return f"[検索エラー] {e}"

def process_and_save_thread(messages: list) -> bool:
    import thread_db
    tracker = CostTracker()
    last_question = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "不明")
    last_assistant = messages[-1]["content"] if messages and messages[-1]["role"] == "assistant" else ""
    prompt = f"以下の会話のタイトル(30字以内)と重要語句を抽出してください。\n質問: {last_question}\n回答: {last_assistant[:300]}"
    response = call_agent("ga", prompt, tracker)
    # response を使って保存
    title = response.split('\n')[0][:50]
    thread_db.save_thread(title, last_assistant, messages)
    try:
        conn = get_connection()
        brain_store(conn, title=f"会話記憶: {title[:30]}", summary="会話履歴の抽出", body=response, tags=["thread_memory"], source="auto_extracted")
        conn.close()
    except: pass
    return True

# ==============================================================================
# メイン・パイプライン
# ==============================================================================

def run(user_input: str, response_language: str = "日本語", status_callback=None, clone_name: str = "佐藤", user_name: str = "ユーザー", ai_engine: str = "gemini/gemini-2.5-flash") -> tuple[str, CostTracker]:
    tracker = CostTracker(ai_engine=ai_engine)
    if status_callback: status_callback("🔍 脳内キャッシュを確認中...")
    
    conn = get_connection()
    cached = check_brain_cache(conn, user_input)
    conn.close()
    if cached:
        return f"🧠🐾 **(キャッシュから即答)**\n\n{cached}", tracker

    # 長文対応: 脳内検索には先頭200文字のみ使用（指示部分だけで知識を引く）
    brain_query = user_input[:200]
    brain_knowledge = get_context_for(brain_query)
    knowledge_found = (brain_knowledge != NO_KNOWLEDGE_MSG)
    
    # 意図分類（_classify_text()で先頭500文字に切り詰め済み）
    if not needs_deep_reasoning(user_input) and not needs_active_search(user_input):
        if status_callback: status_callback("👩 秘書(GA)が応答中...")
        prompt = f"【参考知識】: {brain_knowledge}\n\n【ユーザーの指示】: {user_input}\n※必ず {response_language} で回答してください。"
        response = call_agent("ga", prompt, tracker, ai_engine=ai_engine)
        return response, tracker
    
    # 深い考察 / Web検索
    web_facts = ""
    # 長文対応: URL検出は単純な文字列検索（regexを使わない）
    has_url = ("http://" in user_input or "https://" in user_input)
    
    # URLが直接指定された場合は、不要なキーワード検索 (DuckDuckGo Lite) をスキップする
    if not has_url and (needs_active_search(user_input) or not knowledge_found):
        if status_callback: status_callback("🌐 Web調査を実行中...")
        web_facts = fallback_web_search(user_input)
        if "[検索結果なし]" not in web_facts:
            try:
                conn = get_connection()
                brain_store(conn, title=user_input[:60], summary=web_facts[:300], body=web_facts, tags=["web_search"], source="web_search")
                conn.close()
            except: pass

    if status_callback: status_callback("💡 企画部が推論中...")
    knowledge_section = f"{brain_knowledge} [最新Web検索]: {web_facts[:400]}"
    
    _tools = None
    prompt_append = ""
    if has_url or needs_active_search(user_input):
        _tools = ["browser", "web_search"]
        prompt_append = "\n※ユーザー入力を確認し、Web検索やURLへのアクセスが必要な場合は、必ずブラウザ・検索ツールを用いて情報を取得してから回答してください。"
        
    planning_prompt = (
        f"【自動Web調査システムからの参考知識・検索結果】\n{knowledge_section}\n\n"
        f"【ユーザーの質問・指示】\n{user_input}\n\n"
        f"【あなたへの指示】\n"
        f"上記の情報を踏まえ、日本語で回答してください。{prompt_append}"
    )
    response = call_agent("planning", planning_prompt, tracker, ai_engine=ai_engine, tools=_tools)
    
    # 学習 (良質な回答なら保存)
    if len(response) > 50 and "エラー" not in response:
        try:
            conn = get_connection()
            brain_store(conn, title=f"考察: {user_input[:50]}", summary=response[:200], body=response, tags=["reasoning"], source="deep_reasoning")
            conn.close()
        except: pass

    final_output = f"🧠 **脳内知識からの考察**\n\n{response}\n\n---\n*💡 企画部の推論*"
    return final_output, tracker

if __name__ == "__main__":
    test_input = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "ロボティクスについて"
    print(f"Test Input: {test_input}")
    res, trk = run(test_input)
    print(f"Response:\n{res}\n{trk.summary()}")
