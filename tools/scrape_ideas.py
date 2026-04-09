#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Business Idea Scraper (Sato Clone) - Agentic Browsing Version
指定された評価サイトのURLから、OpenClawのブラウザツールを使って動的サイト（SPA等）を分析し、
VibeCoding適性を評価して佐藤クローンの脳（SQLite）にストックします。
"""

import sys
import os
import re
from datetime import datetime

# coreモジュールへのパス追加
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'core'))
from orchestrator import call_agent, CostTracker
from brain import get_connection, store
from crawler_status import update_status, remove_status

# ==============================================================================
# ログ出力のタイムスタンプ自動付与
# ==============================================================================
import builtins
_orig_print = builtins.print

def ts_print(*args, **kwargs):
    textval = " ".join(str(a) for a in args)
    if "時刻:" in textval or textval.startswith("[20") or textval.startswith("\n") or not textval.strip():
        _orig_print(*args, **kwargs)
    else:
        ts = datetime.now().strftime("[%H:%M:%S]")
        kwargs["flush"] = True
        _orig_print(f"{ts}", *args, **kwargs)

builtins.print = ts_print

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 tools/scrape_ideas.py <URL>")
        sys.exit(1)
        
    base_url = sys.argv[1]
    try:
        max_depth = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    except ValueError:
        max_depth = 1
        
    ai_engine = sys.argv[3] if len(sys.argv) > 3 else "Gemini 2.5 Flash"
        
    print(f"【手動 / MANUAL】 🚀 [INIT] 起点URL: {base_url} | 深度: {max_depth} (Agentic Browser)", flush=True)
    print(f"【手動 / MANUAL】    時刻: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    tracker = CostTracker(ai_engine=ai_engine)
    job_id = f"scrape_{os.getpid()}"
    
    update_status(
        job_id=job_id,
        crawler_type="scrape_ideas",
        site=base_url,
        total=-1,
        crawled=0,
        data_bytes=0,
        tags=0,
        status="running"
    )
    
    # ---------------------------------------------------------
    # ステップ1: 有望リンクの自律探索 (SPA対応)
    # ---------------------------------------------------------
    print(f"【手動 / MANUAL】 🔍 [STEP 1] エージェントによる自律探索を開始します: {base_url}", flush=True)
    
    index_prompt = f"""
あなたは佐藤デジタルクローン組織の調査コマンドです。
必ずあなたの持つ「browser（またはweb_search）」ツールを使って、以下のURLにアクセスしてください。
サイト（SPAなどの動的コンテンツを含む）を読み込み、ソフトウェアやWebサービスの詳細説明・レビュー・リポジトリなどが載っている「可能性がある個別ページのURL」を「すべて」見つけ出し、そのURLのみを抽出してください。
広告や全く関係ないページは除外しますが、ビジネスアイデアの参考になりそうなものは積極的にリストアップしてください。

対象URL: {base_url}

出力フォーマット（各行に取得したURLのみを記載、余計な説明は一切不要）:
[URL 1]
[URL 2]
[URL 3]
...
"""
    try:
        print(f"【手動 / MANUAL】    ⏳ AIがブラウザでサイトを読み込み・探索中... (数十秒かかる場合があります)", flush=True)
        # ツールとして browser, web_search を渡す
        index_response = call_agent("planning", index_prompt, tracker, ai_engine=ai_engine, tools=["browser", "web_search"])
        
        target_urls = [line.strip() for line in index_response.split('\n') if line.strip().startswith('http')]
        print(f"【手動 / MANUAL】       → {len(target_urls)}件の有望リンクを発見", flush=True)
    except Exception as e:
        print(f"      ⚠️ 探索時のエラー: {e}")
        update_status(
            job_id=job_id, crawler_type="scrape_ideas", site=base_url,
            total=-1, crawled=0, data_bytes=0, tags=0, status="error"
        )
        sys.exit(1)
        
    # 重複排除
    target_urls = list(dict.fromkeys(target_urls))

    if not target_urls:
        print("⚠️ 有望な個別ページのURLが見つかりませんでした。起点URLのみで直接評価を試みます。")
        target_urls = [base_url]
    else:
        print(f"🎯 以下の {len(target_urls)} 件の個別ページを深堀り（ディープクロール）対象に決定しました:")
        for t_url in target_urls:
            print(f"   - {t_url}")
            
    print("\n---------------------------------------------------------")
    
    # ---------------------------------------------------------
    # ステップ2: 個別ページのディープ解析と評価 (Agentic)
    # ---------------------------------------------------------
    conn = get_connection()
    stored_count = 0
    total_data_bytes = 0
    collected_tags = []
    
    update_status(
        job_id=job_id,
        crawler_type="scrape_ideas",
        site=base_url,
        total=len(target_urls),
        crawled=0,
        data_bytes=total_data_bytes,
        tags=collected_tags,
        status="running"
    )
    
    for t_url in target_urls:
        print(f"【手動 / MANUAL】 📖 [STEP 2] 自律ブラウジングによる詳細解析中: {t_url}", flush=True)
            
        eval_prompt = f"""
あなたは自律型リサーチエージェントです。以下の自律学習ループを実行してください。

1. **情報収集**: `browser` ツールを利用して、以下のURLを精読してください。
   対象URL: {t_url}
   
2. **自己反省と関心の確認**: ファイル操作ツール（`fs_read` や `read_file`等）を使って `/app/data/INTEREST_TAGS.md` を読み込み、現在のあなたの「関心ベクトル（Weight）」を確認してください。

3. **知識の統合と進化**:
   - 記事の内容が既存の関心と結びつく場合、そこから得られた新しい「深掘りポイント（ベクトル）」を見つけ出してください。
   - もし全く新しい重要な概念や技術を見つけた場合は、新しいタグとして定義してください。
   - **必ずファイル書き込みツール（`fs_write` や `fs_edit`、またはファイルの置換機能）を使用して、`/app/data/INTEREST_TAGS.md` を直接上書き・更新してください。このステップは絶対に省略しないでください。**

4. **最終報告**:
   `/app/data/INTEREST_TAGS.md` の更新が完了したら、今回どのような新しい知識を得て、どのように関心パラメーターを更新したかの「簡潔なサマリー（Markdown形式）」を最終回答として出力してください。
"""
        response = call_agent("planning", eval_prompt, tracker, ai_engine=ai_engine, tools=["browser", "web_search", "read", "write", "edit"])
        
        # 応答をパースしてDBに保存（ここでは詳細なパースは行わず、エージェントのサマリーをストックするだけにする）
        srv = response.strip()
        if not srv or "エラー" in srv:
            print("   ⚠️ 有効なフォーマットで回答が得られませんでした。スキップします。")
            
            update_status(
                job_id=job_id,
                crawler_type="scrape_ideas",
                site=base_url,
                total=len(target_urls),
                crawled=target_urls.index(t_url) + 1,
                data_bytes=total_data_bytes,
                tags=collected_tags,
                status="running"
            )
            continue
            
        try:
            # エージェントが返したサマリーをそのまま保存
            name = f"自動パトロール報告 ({datetime.now().strftime('%m/%d')})"
            cat = "自動リサーチ"
            summary = srv[:300]
            
            tags = ["patrol_research", "autonomous_learning"]
            
            store(
                conn,
                title=f"🧠 自己学習ログ: {base_url[:30]}...",
                summary=summary,
                body=srv,
                tags=tags,
                source="scrape_ideas_deep",
                relevance=1.0
            )
            print(f"【手動 / MANUAL】    ✅ 学習ログ保存完了", flush=True)
            stored_count += 1
            for tag in tags:
                if tag not in collected_tags:
                    collected_tags.append(tag)
            total_data_bytes += len(srv.encode('utf-8'))
            
        except Exception as e:
            print(f"   ⚠️ パースエラー: {e}")
            
        # ステータス更新
        update_status(
            job_id=job_id,
            crawler_type="scrape_ideas",
            site=base_url,
            total=len(target_urls),
            crawled=target_urls.index(t_url) + 1,
            data_bytes=total_data_bytes,
            tags=collected_tags,
            status="running"
        )
            
    conn.close()
    
    print(f"\n🎉 完了! {stored_count}件の有望ビジネスアイデアを脳にディープ・ストックしました。")
    print("  CLIで `/ideas` コマンドを実行して確認してください。")
    print(tracker.summary())
    
    update_status(
        job_id=job_id,
        crawler_type="scrape_ideas",
        site=base_url,
        total=len(target_urls),
        crawled=len(target_urls),
        data_bytes=total_data_bytes,
        tags=collected_tags,
        status="completed"
    )

if __name__ == "__main__":
    main()
