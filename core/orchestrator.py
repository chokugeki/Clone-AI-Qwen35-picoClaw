#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Sato Clone Organization - Multi-Agent Orchestrator
OpenClawのagentコマンドを介して、複数のエージェントを順次呼び出し、
Chain of Thought パイプラインを実現するオーケストレーターです。

トークン節約ガードレール:
- Lazy Delegation: 雑談はGA 1回で完結
- 最大4回のLLM呼び出し制限
- 各エージェント出力の文字数制限
- コストログの自動出力
"""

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

# ==============================================================================
# 定数
# ==============================================================================

# 会話履歴（直近5ターン保持）
conversation_history: list[dict] = []  # [{"user": "...", "assistant": "..."}]
MAX_HISTORY = 5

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

def needs_deep_reasoning(user_input: str) -> bool:
    for pattern in DEEP_REASONING_PATTERNS:
        if re.search(pattern, user_input): return True
    return False

def needs_active_search(user_input: str) -> bool:
    for pattern in ACTIVE_SEARCH_PATTERNS:
        if re.search(pattern, user_input): return True
    return False

# ==============================================================================
# コスト追跡
# ==============================================================================

class CostTracker:
    def __init__(self, ai_engine: str = "Gemini 1.5 Flash"):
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
    "agents": { "defaults": { "workspace": "/app/data", "model": "google/gemini-2.5-flash" } },
    "models": {
        "providers": {
            "google": {
                "api": "google-generative-ai",
                "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
                "apiKey": "",
                "models": [
                    { "id": "gemini-2.5-flash", "name": "Gemini 2.5 Flash", "contextWindow": 16384 },
                    { "id": "gemini-2.5-pro", "name": "Gemini 2.5 Pro", "contextWindow": 32768 }
                ]
            },
            "ollama": {
                "api": "ollama",
                "baseUrl": "http://host.docker.internal:11434",
                "models": [
                    { 
                        "id": "qwen3.5:4b", 
                        "name": "Qwen 3.5 4B",
                        "contextWindow": 16384,
                        "maxTokens": 1024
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
        "mode": "local"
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
        
    is_bitnet = "BitNet" in ai_engine
    is_qwen = ("Local" in ai_engine or "Qwen" in ai_engine) and not is_bitnet
    
    final_config = copy.deepcopy(OPENCLAW_BASE_CONFIG)
    
    if is_bitnet: 
        final_config["agents"]["defaults"]["model"] = "openai//code/models/BitNet-b1.58-2B-4T/ggml-model-i2_s.gguf"
    elif is_qwen: 
        final_config["agents"]["defaults"]["model"] = "ollama/qwen3.5:4b"
    else:
        if "Pro" in ai_engine: final_config["agents"]["defaults"]["model"] = "google/gemini-2.5-pro"
        else: final_config["agents"]["defaults"]["model"] = "google/gemini-2.5-flash"
    
    # --------------------------------------------------------------------------
    # APIキーの取得と設定同期
    # --------------------------------------------------------------------------
    api_key = os.getenv("GLOBAL_API_KEY", "")
    
    # スクリプトの場所基準で config/global.env を探す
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
    
    config_json = json.dumps(final_config, indent=2)
    
    # 組織のルートの config/openclaw.json に書き出す (ホスト側)
    host_config_path = os.path.abspath(os.path.join(base_dir, "..", "config", "openclaw.json"))
    
    try:
        with open(host_config_path, "w", encoding="utf-8") as f:
            f.write(config_json)
        
        # docker cp で上書き
        # WSL環境の場合、docker.exe はWindows側のパスを期待するため変換を試みる
        target_path = host_config_path
        if host_config_path.startswith("/mnt/"):
            try:
                wsl_res = subprocess.run(["wslpath", "-w", host_config_path], capture_output=True, text=True, timeout=5)
                if wsl_res.returncode == 0:
                    target_path = wsl_res.stdout.strip()
            except: pass

        cp_res = subprocess.run(["docker.exe", "cp", target_path, f"{CONTAINER_NAME}:/home/node/.openclaw/openclaw.json"], capture_output=True, text=True, timeout=10)
        if cp_res.returncode != 0:
            print(f"DEBUG: docker cp failed: {cp_res.stderr}")
        else:
            print(f"DEBUG: Config applied to {CONTAINER_NAME} via {target_path} (API Key synced). Waiting 5s for gateway reload...")
            time.sleep(5)
            _LAST_APPLIED_ENGINE = ai_engine
    except Exception as e: 
        print(f"設定同期エラー: {e}")

def call_agent(agent_name: str, message: str, tracker: CostTracker, ai_engine: str = "gemini/gemini-1.5-flash", tools: list = None) -> str:
    if "BitNet" in ai_engine:
        return "[エラー] 現在、BitNetモデルはOpenClawエージェントの推論に必要な機能(Tool Calling)に未対応です。設定(歯車マーク)から「Gemini」または「Qwen」を選択してください。"
        
    prompt_path = AGENT_PROMPTS.get(agent_name)
    if not prompt_path: return f"[エラー] 未知のエージェント: {agent_name}"
    
    start = time.time()
    _apply_engine_config(ai_engine)
    
    sanitized_message = message.replace('\n', ' ').strip()
    sanitized_message = re.sub(r'\s{2,}', ' ', sanitized_message).encode('utf-8', errors='replace').decode('utf-8')

    print(f"--- [{agent_name}] LLM Call Start (Timeout: {LLM_CALL_TIMEOUT}s) ---")
    try:
        # プロンプト(IDENTITY.md)取得
        cat_result = subprocess.run(["docker.exe", "exec", CONTAINER_NAME, "cat", prompt_path], capture_output=True, text=True, timeout=5)
        prompt_content = cat_result.stdout.strip() if cat_result.returncode == 0 else ""
        combined_message = f"{prompt_content}\n\nユーザーメッセージ: {sanitized_message}"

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
                
            tools_flag = f" --tools {','.join(tools)}" if tools else ""
            
            docker_exec_cmd = [
                "docker.exe", "exec", "-e", f"GEMINI_API_KEY={api_key}", "-e", f"GLOBAL_API_KEY={api_key}",
                CONTAINER_NAME, "sh", "-c", f'openclaw agent --local --to internal{tools_flag} -m "$(cat {container_prompt_path})"'
            ]
            
            result = subprocess.run(docker_exec_cmd, capture_output=True, text=True, timeout=LLM_CALL_TIMEOUT)
            duration = time.time() - start
            
            # クリーンアップ
            if os.path.exists(host_prompt_path): os.remove(host_prompt_path)
            
        except Exception as e:
            return f"[エラー] {agent_name}: 実行準備エラー: {e}"
        
        if result.returncode != 0:
            err_msg = result.stderr.strip() or result.stdout.strip() or "Unknown Error"
            return f"[エラー] {agent_name}: {err_msg}"


        
        raw_output = result.stdout.strip()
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
    search_query = re.sub(r'https?://[^\s,]+', '', query).strip() or query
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
        conversation_history.append({"user": user_input, "assistant": cached[:200]})
        return f"🧠🐾 **(キャッシュから即答)**\n\n{cached}", tracker

    history_text = " ".join([f"{user_name}: {h['user'][:50]} クローン: {h['assistant'][:50]}" for h in conversation_history[-3:]])
    brain_knowledge = get_context_for(user_input)
    knowledge_found = (brain_knowledge != NO_KNOWLEDGE_MSG)
    
    # 意図分類
    if not needs_deep_reasoning(user_input) and not needs_active_search(user_input):
        if status_callback: status_callback("👩 秘書(GA)が応答中...")
        prompt = f"{user_input}\nContext: {brain_knowledge}\nReply in {response_language}."
        response = call_agent("ga", prompt, tracker, ai_engine=ai_engine)
        conversation_history.append({"user": user_input, "assistant": response[:200]})
        return response, tracker
    
    # 深い考察 / Web検索
    web_facts = ""
    if needs_active_search(user_input) or not knowledge_found:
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
    planning_prompt = (
        f"あなたは{clone_name}のクローンです。以下の知識に基づき、{user_name}さんの質問に日本語で回答してください。\n"
        f"履歴: {history_text}\n質問: {user_input}\n知識: {knowledge_section}"
    )
    response = call_agent("planning", planning_prompt, tracker, ai_engine=ai_engine)
    
    # 学習 (良質な回答なら保存)
    if len(response) > 50 and "エラー" not in response:
        try:
            conn = get_connection()
            brain_store(conn, title=f"考察: {user_input[:50]}", summary=response[:200], body=response, tags=["reasoning"], source="deep_reasoning")
            conn.close()
        except: pass

    final_output = f"🧠 **脳内知識からの考察**\n\n{response}\n\n---\n*💡 企画部の推論*"
    conversation_history.append({"user": user_input, "assistant": response[:200]})
    while len(conversation_history) > MAX_HISTORY: conversation_history.pop(0)
    return final_output, tracker

if __name__ == "__main__":
    test_input = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "ロボティクスについて"
    print(f"Test Input: {test_input}")
    res, trk = run(test_input)
    print(f"Response:\n{res}\n{trk.summary()}")
