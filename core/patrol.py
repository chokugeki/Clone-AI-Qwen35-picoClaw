#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Sato Clone Organization - Autonomous Patrol Worker
自律的に情報を収集し、佐藤氏に有益な知識を蓄積するワーカー。

Usage:
    python3 patrol.py --once       # 1回だけ実行（テスト用）
    python3 patrol.py              # APSchedulerで定期実行
"""

import sys
import os
import json
import time
import re
from datetime import datetime
from pathlib import Path

# core/ 内のモジュールをインポート
_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _DIR)
from brain import init_db, store as brain_store, get_context_for, get_connection, get_interests, stats
from orchestrator import call_agent, direct_llm_call, CostTracker, MAX_OUTPUT_CHARS
from crawler_status import update_status, remove_status
from web_utils import crawl_urls
from social_search import search_social

# ==============================================================================
# 定数
# ==============================================================================

CONFIG_PATH = os.path.join(_DIR, "..", "config", "patrol_config.yaml")
ALERT_LOG_PATH = os.path.join(_DIR, "..", "data", "patrol_alerts.json")
STATE_PATH = os.path.join(_DIR, "..", "data", "patrol_state.json")
SITES_LIST_PATH = os.path.join(_DIR, "..", "data", "patrol_sites.txt")

# ==============================================================================
# 設定読み込み
# ==============================================================================
SETTINGS_PATH = os.path.join(_DIR, "..", "data", "settings.json")

def load_config() -> dict:
    """patrol_config.yamlとsettings.jsonをマージして読み込む"""
    config = {}
    try:
        import yaml
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f).get("patrol", {})
    except ImportError:
        # PyYAML未インストール時は簡易パース
        config = {
            "interval_hours": 6,
            "max_cost_per_run_usd": 0.01,
            "topics": [
                "最新 AIエージェント AGI ニュース",
                "軽量LLM 新モデル リリース",
                "マルチエージェント オーケストレーション 最新動向",
                "ヒューマノイドロボット 最新ニュース",
                "AI医療 最新研究",
            ],
            "alert_threshold": 0.7,
        }
    
    # settings.json でオーバーライド
    try:
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                settings = json.load(f)
            if "patrol_interval_hours" in settings:
                config["interval_hours"] = settings["patrol_interval_hours"]
            if "patrol_max_topics" in settings:
                config["max_topics"] = settings["patrol_max_topics"]
    except Exception as e:
        print(f"Failed to load settings.json: {e}")
        
    return config


# ==============================================================================
# ページクロール機能
# ==============================================================================

# Crawler logic moved to web_utils.py

# ==============================================================================
# パトロール実行
# ==============================================================================

def _load_state() -> dict:
    try:
        if os.path.exists(STATE_PATH):
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        else:
            fallback = os.path.join(_DIR, "..", "patrol_state.json")
            if os.path.exists(fallback):
                with open(fallback, "r", encoding="utf-8") as f:
                    return json.load(f)
    except Exception:
        pass
    return {"last_index": 0}

def _save_state(index: int):
    try:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"last_index": index}, f)
    except PermissionError:
        fallback = os.path.join(_DIR, "..", "patrol_state.json")
        try:
            with open(fallback, "w", encoding="utf-8") as f:
                json.dump({"last_index": index}, f)
        except Exception as e:
            print(f"Failed to save state to fallback: {e}")
    except Exception as e:
        print(f"Failed to save state: {e}")

def run_patrol_once(config: dict = None) -> dict:
    """
    1回のパトロールを実行する。
    """
    if config is None:
        config = load_config()
    
    ai_engine = config.get("ai_engine", "gemini/gemini-2.5-flash")
    
    conn = get_connection()
    
    # 静的トピック + 動的トピック（興味）
    topics = config.get("topics", [])
    
    # ユーザー指定のカスタムリスト (TXTファイル) のロード
    try:
        sites_file = SITES_LIST_PATH
        if not os.path.exists(sites_file):
            # プロジェクトルートにフォールバック
            sites_file = os.path.join(_DIR, "..", "patrol_sites.txt")
            
        if os.path.exists(sites_file):
            with open(sites_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        # "site:" プレフィックスを付けるか、そのまま追加
                        if line.startswith("http"):
                            topics.append(f"サイト巡回: {line}")
                        else:
                            topics.append(line)
    except Exception as e:
        print(f"カスタムリストの読み込みエラー: {e}")
        
    try:
        interests = get_interests(conn)
        for interest in interests:
            topics.append(f"最新情報: {interest['keyword']}")
    except Exception as e:
        print(f"興味の読み込みエラー: {e}")
        
    if not topics:
        print("トピックがありません。")
        conn.close()
        return {}

    alert_threshold = config.get("alert_threshold", 0.7)
    max_cost = config.get("max_cost_per_run_usd", 0.01)
    
    state = _load_state()
    start_index = state.get("last_index", 0)
    if start_index >= len(topics):
        start_index = 0
        
    tracker = CostTracker()
    results = []
    alerts = []
    total_stored = 0
    total_data_bytes = 0
    collected_tags = []
    
    # 状態のトラッキング
    job_id = f"patrol_{int(time.time())}"
    update_status(
        job_id=job_id,
        crawler_type="patrol",
        site="Initial sweep start",
        total=len(topics),
        crawled=0,
        data_bytes=0,
        tags=0,
        status="running"
    )
    
    print(f"【自動 / AUTO】 🔍 パトロール開始: {len(topics)}トピック (Resume from: {start_index}) | 上限: ${max_cost}", flush=True)
    print(f"【自動 / AUTO】    時刻: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    print()
    
    current_index = start_index
    max_process_per_run = config.get("max_topics", 10)

    # 今回のパトロール対象トピックを確定
    target_topics = topics[current_index:current_index + max_process_per_run]
    if not target_topics:
        current_index = 0
        target_topics = topics[:max_process_per_run]

    print(f"【自動 / AUTO】 📋 議事録を作成中。OpenClawに全 {len(target_topics)} 件のパトロールを全権委譲します...", flush=True)
    update_status(
        job_id=job_id,
        crawler_type="patrol",
        site="OpenClaw 自律エージェントに委譲中",
        total=len(topics),
        crawled=current_index,
        data_bytes=total_data_bytes,
        tags=collected_tags,
        status="running"
    )

    # URLトピックはPythonがコンテンツ取得、キーワードはOpenClawが自律調査する
    crawl_depth = config.get("crawl_depth", 1)
    pre_fetched_facts = {}  # URL -> facts のキャッシュ
    keyword_topics = []

    for topic in target_topics:
        is_url = topic.startswith("サイト巡回: http") or topic.startswith("http")
        if is_url:
            url_target = topic.replace("サイト巡回: ", "").strip()
            print(f"【自動 / AUTO】   🕸️ 事前クロール: {url_target[:60]}", flush=True)
            facts = crawl_urls(url_target, max_depth=crawl_depth)
            if facts and not facts.startswith("[エラー]"):
                pre_fetched_facts[topic] = facts[:3000]
            else:
                print(f"【自動 / AUTO】   ⚠️ クロール失敗（スキップ）: {url_target[:40]}", flush=True)
        else:
            keyword_topics.append(topic)

    # ======================================================================
    # Python直接実行パトロール (MCP/OpenClaw非依存)
    # キーワード → social_search で Reddit/X 検索 → Gemini で分析
    # URL → crawl_urls で取得済み → Gemini で分析
    # ======================================================================
    agenda_sections = []

    # --- キーワードトピックの SNS 検索 (Python直接) ---
    if keyword_topics:
        print(f"【自動 / AUTO】 🔎 キーワード {len(keyword_topics)}件 のSNS検索を開始...", flush=True)
        for kw_topic in keyword_topics:
            # 「最新情報: 」等のプレフィックスを除去して検索クエリにする
            search_query = kw_topic
            for prefix in ["最新情報: ", "サイト巡回: ", "最新 "]:
                if search_query.startswith(prefix):
                    search_query = search_query[len(prefix):]
            
            print(f"【自動 / AUTO】   🌐 SNS検索: {search_query[:50]}", flush=True)
            try:
                social_results = search_social(search_query, platforms=["reddit", "twitter"])
                social_text_parts = []
                for platform, result_text in social_results.items():
                    if result_text and not result_text.startswith("[Reddit エラー]") and not result_text.startswith("[X/Twitter] 「"):
                        social_text_parts.append(result_text[:2000])
                        print(f"【自動 / AUTO】     ✅ {platform}: {len(result_text)}文字取得", flush=True)
                    else:
                        print(f"【自動 / AUTO】     ⚠️ {platform}: 取得失敗/該当なし", flush=True)
                
                if social_text_parts:
                    combined_social = "\n\n".join(social_text_parts)
                    agenda_sections.append(
                        f"【SNS検索結果】 元トピック: {kw_topic}\n{combined_social}"
                    )
            except Exception as e:
                print(f"【自動 / AUTO】     ❌ SNS検索エラー: {e}", flush=True)

    # --- 事前クロール済みURLコンテンツ ---
    if pre_fetched_facts:
        for topic, facts in pre_fetched_facts.items():
            agenda_sections.append(
                f"【事前収集済みコンテンツ】\n"
                f"元URL: {topic}\n"
                f"内容（抜粋）:\n{facts[:2000]}"
            )

    if not agenda_sections:
        print("【自動 / AUTO】 ⚠️ 調査可能なトピックがありませんでした。", flush=True)
        processed_count = len(target_topics)
        current_index = (current_index + len(target_topics)) % len(topics)
    else:
        full_agenda = "\n\n".join(agenda_sections)
        patrol_prompt = (
            f"あなたは「Sato Digital Clone」の自律パトロールAIです。\n"
            f"以下はPythonが自動収集したSNS検索結果とWebコンテンツです。\n"
            f"これらの情報を多角的に分析し、ユーザー（佐藤氏）にとって高い価値がある発見を抽出してください。\n\n"
            f"【分析の指針】\n"
            f"1. 単なる要約ではなく、その事実が将来どんな影響を与えるか（インパクト）を深く考察してください。\n"
            f"2. 複数の情報源から共通するトレンドがあるか確認してください。\n"
            f"3. 専門用語や固有名詞を正確に抽出し、タグとして整理してください。\n\n"
            f"{full_agenda}\n\n"
            f"━━━ 出力フォーマット（重要な発見ごとに繰り返す）━━━\n"
            f"---REPORT_START---\n"
            f"関連度: (0.0〜1.0)\n"
            f"トレンドスコア: (0〜100 - 世間での話題性や急上昇度)\n"
            f"見出し: (最も重要な事実を1行で)\n"
            f"媒体: (X / Reddit / ニュースサイト 等)\n"
            f"元トピック: (調査のきっかけとなったキーワード)\n"
            f"タグ: (固有名詞・技術名を3〜7個、カンマ区切り)\n"
            f"インパクト: (このニュースが業界や社会に与える短期的/長期的影響を2行で)\n"
            f"レポート:\n"
            f"(詳細な事実関係、技術的背景、そして佐藤氏への具体的な示唆を含む深い考察)\n"
            f"---REPORT_END---"
        )

        print(f"【自動 / AUTO】 🤖 Gemini-Direct で分析開始（MCP非依存モード）...", flush=True)
        _llm_start = time.time()
        all_reports_text = direct_llm_call(patrol_prompt, ai_engine=ai_engine)
        _llm_duration = time.time() - _llm_start
        tracker.record("patrol_direct", len(patrol_prompt), len(all_reports_text), _llm_duration, model_name=ai_engine)
        processed_count = len(target_topics)
        current_index = (current_index + processed_count) % len(topics)

        # 構造化レポートのパース
        TAG_BLACKLIST = {
            "http", "https", "com", "www", "url", "note", "net", "org", "jp",
            "ログイン", "利用規約", "記事", "ニュース", "更新", "最新", "巡回", "パトロール", "patrol",
            "要約", "考察", "分析", "レポート", "クリック", "メニュー", "一覧", "詳細", "続き",
            "ai", "人工知能"
        }
        reports_raw = all_reports_text.split("---REPORT_START---")[1:]
        for raw_rep in reports_raw:
            if "---REPORT_END---" in raw_rep:
                rep = raw_rep.split("---REPORT_END---")[0].strip()
            else:
                rep = raw_rep.strip()
            if not rep:
                continue

            relevance_match = re.search(r'関連度[:：]\s*([\d.]+)', rep)
            relevance_score = float(relevance_match.group(1)) if relevance_match else 0.5

            trend_match = re.search(r'トレンドスコア[:：]\s*(\d+)', rep)
            trend_score = int(trend_match.group(1)) if trend_match else 50

            current_tags = []
            tags_match = re.search(r'タグ[:：]\s*(.*?)(?:\n|$|インパクト:|レポート:)', rep, re.IGNORECASE | re.DOTALL)
            if tags_match:
                raw_tags = re.split(r'[,，、\s]+', tags_match.group(1))
                for t in raw_tags:
                    t = t.strip().lower()
                    if t and len(t) >= 2 and t not in TAG_BLACKLIST and not re.match(r'^[0-9.]+$', t):
                        current_tags.append(t)
            current_tags = list(dict.fromkeys(current_tags))[:7]
            if not current_tags:
                current_tags = ["patrol"]
            else:
                current_tags.append("patrol")
            for ct in current_tags:
                if ct not in collected_tags:
                    collected_tags.append(ct)

            impact_match = re.search(r'インパクト[:：]\s*(.*?)(?:\n|$|レポート:)', rep, re.IGNORECASE | re.DOTALL)
            impact_text = impact_match.group(1).strip() if impact_match else ""

            insight_match = re.search(r'レポート[:：]\s*(.*)', rep, re.IGNORECASE | re.DOTALL)
            summary_insight = insight_match.group(1).strip() if insight_match else rep

            headline_match = re.search(r'見出し[:：]\s*(.*?)(?:\n|$)', rep, re.IGNORECASE)
            medium_match   = re.search(r'媒体[:：]\s*(.*?)(?:\n|$)', rep, re.IGNORECASE)
            src_topic_match = re.search(r'元トピック[:：]\s*(.*?)(?:\n|$)', rep, re.IGNORECASE)

            headline  = headline_match.group(1).strip()  if headline_match  else "自律パトロール レポート"
            medium    = medium_match.group(1).strip()    if medium_match    else "Web"
            src_topic = src_topic_match.group(1).strip() if src_topic_match else "自動"

            tags_str = ", ".join([t for t in current_tags if t != "patrol"])
            display_summary = f"**媒体**: {medium} | **元検索**: {src_topic} | **Trend**: {trend_score}%\n**タグ**: {tags_str}\n\n{summary_insight[:250]}..."
            enriched_body   = f"【AIの深い考察と要約 (Agent-Reach自律収集)】\n{summary_insight}"

            kid = brain_store(
                conn,
                title=headline,
                summary=display_summary,
                body=enriched_body,
                tags=current_tags,
                source="trend_topic",
                relevance=min(1.0, relevance_score),
                trend_score=trend_score,
                impact=impact_text
            )
            total_stored += 1
            total_data_bytes += len(rep.encode('utf-8'))

            result = {
                "topic": src_topic,
                "knowledge_id": kid,
                "relevance": relevance_score,
                "judgment": summary_insight[:200],
                "is_alert": relevance_score >= alert_threshold,
            }
            results.append(result)

            if relevance_score >= alert_threshold:
                alerts.append({
                    "timestamp": datetime.now().isoformat(),
                    "topic": src_topic,
                    "relevance": relevance_score,
                    "summary": summary_insight[:200],
                })
                print(f"【自動 / AUTO】   🔔 有益発見! {headline[:40]}... (関連度: {relevance_score:.1f})", flush=True)
            else:
                print(f"【自動 / AUTO】   📦 保存: {headline[:40]}... (関連度: {relevance_score:.1f})", flush=True)

            update_status(
                job_id=job_id,
                crawler_type="patrol",
                site=src_topic[:100],
                total=len(topics),
                crawled=current_index,
                data_bytes=total_data_bytes,
                tags=collected_tags,
                status="running",
                recent_finding=headline
            )
            
    # レジューム状態を保存
    _save_state(current_index)
    
    # ジョブ完了
    update_status(
        job_id=job_id,
        crawler_type="patrol",
        site="Completed sweep",
        total=len(topics),
        crawled=processed_count,
        data_bytes=total_data_bytes,
        tags=collected_tags,
        status="completed"
    )
    
    conn.close()
    
    # アラートログに追記
    if alerts:
        _append_alerts(alerts)
    
    # サマリー
    summary = {
        "timestamp": datetime.now().isoformat(),
        "topics_checked": len(results),
        "knowledge_stored": total_stored,
        "alerts": len(alerts),
        "cost": tracker.summary(),
    }
    
    print(f"\n{'='*50}")
    print(f"📊 パトロール完了")
    print(f"   調査: {len(results)}トピック | 保存: {total_stored}件 | アラート: {len(alerts)}件")
    print(f"   {tracker.summary()}")
    
    return summary


def _estimate_cost(tracker: CostTracker) -> float:
    """現在の推定コストを計算する"""
    total_input = sum(c["input_chars"] for c in tracker.calls)
    total_output = sum(c["output_chars"] for c in tracker.calls)
    est_input_tokens = int(total_input * 1.5)
    est_output_tokens = int(total_output * 1.5)
    return (est_input_tokens * 0.15 + est_output_tokens * 0.60) / 1_000_000


def _append_alerts(alerts: list[dict]):
    """アラートログに追記する"""
    existing = []
    try:
        if os.path.exists(ALERT_LOG_PATH):
            with open(ALERT_LOG_PATH, "r", encoding="utf-8") as f:
                existing = json.load(f)
    except (json.JSONDecodeError, PermissionError):
        pass
    
    existing.extend(alerts)
    
    # 最新100件のみ保持
    existing = existing[-100:]
    
    try:
        os.makedirs(os.path.dirname(ALERT_LOG_PATH), exist_ok=True)
        with open(ALERT_LOG_PATH, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
    except PermissionError:
        # data/ がroot所有の場合はプロジェクトルートにフォールバック
        fallback = os.path.join(_DIR, "..", "patrol_alerts.json")
        with open(fallback, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)


# ==============================================================================
# スケジューラー
# ==============================================================================

def run_scheduled(config: dict = None):
    """APSchedulerで定期的にパトロールを実行する"""
    if config is None:
        config = load_config()
    
    interval_hours = config.get("interval_hours", 6)
    
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        
        scheduler = BlockingScheduler()
        scheduler.add_job(
            run_patrol_once,
            'interval',
            hours=interval_hours,
            args=[config],
            id='patrol_job',
            name=f'Sato Patrol (every {interval_hours}h)',
        )
        
        print(f"🤖 自律パトロール・スケジューラー起動")
        print(f"   間隔: {interval_hours}時間ごと")
        print(f"   トピック数: {len(config.get('topics', []))}")
        print(f"   Ctrl+Cで停止")
        print()
        
        # 初回はすぐ実行
        run_patrol_once(config)
        
        scheduler.start()
        
    except ImportError:
        print("⚠️ APSchedulerが見つかりません。")
        print("   pip install apscheduler でインストールするか、")
        print("   --once フラグで1回のみ実行してください。")
        sys.exit(1)
    except (KeyboardInterrupt, SystemExit):
        print("終了します。")


# ==============================================================================
# エントリポイント
# ==============================================================================

if __name__ == "__main__":
    # DBを初期化
    init_db()
    
    if "--once" in sys.argv:
        result = run_patrol_once()
    else:
        run_scheduled()
