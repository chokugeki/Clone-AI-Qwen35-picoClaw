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
あなたは佐藤デジタルクローン組織の思考コアです。
必ず「browser」ツールを使って、以下のWebページ URL にアクセスし、サイトのテキストデータや内容を読み取ってください。
読み取った内容から、個人開発やVibe Coding（AI支援コーディング）のインスピレーションになりそうな「ソフトウェア／Webサービス」または「製品アイデア」を抽出し評価してください。

出力は以下のフォーマットに厳密に従ってください。

フォーマット:
【サービス名】: [サービス名]
【カテゴリ】: [業種やカテゴリ。例: HR, CRM, 医療, 予約システム などシンプルに1単語程度で]
【URL】: [{t_url}]
【評価星数】: [有望かどうかを★1〜★5で評価。例: ★★★☆☆]
【サマリー】: [どんなサービスか、なぜ日本市場や特定ニッチで需要があるのかを簡潔に]
【VibeCoding適性】: [【A】比較的容易, 【B】中規模, 【C】難しい のいずれか]
【詳細な実装アイデア】: 
[このアプリを実際にVibe Codingで一人で作るとしたら、どのような機能が必要か、どの部分が（AIを活用すれば）簡単に作れそうか、収益化やユーザー獲得のポイントは何かなど、開発者目線での『詳細な企画・要約』を3〜5段落程度の丁寧な文章で記述してください。不要な出力は避けてください。]

抽出元ページURL: {t_url}
"""
        response = call_agent("planning", eval_prompt, tracker, ai_engine=ai_engine, tools=["browser", "web_search"])
        
        # 応答をパースしてDBに保存
        srv = response.strip()
        if not srv or not re.search(r'【サービス名】[:：]', srv):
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
            # 正規表現による柔軟な抽出
            def extract_field(field_name, text):
                pattern = rf'【{field_name}】[:：]\s*(.*?)(?:\n【|$)'
                match = re.search(pattern, text, re.DOTALL)
                return match.group(1).strip() if match else None

            name = extract_field("サービス名", srv)
            cat = extract_field("カテゴリ", srv)
            summary = extract_field("サマリー", srv)
            
            if not name:
                try:
                    name = srv.split("【サービス名】:")[1].split("\n")[0].strip()
                except:
                    name = "不明なサービス"

            if not cat: cat = "未分類"
            if not summary: summary = "説明なし"
            
            tags = ["biz_idea", f"category:{cat}"]
            
            store(
                conn,
                title=f"💡 有望サービス: {name}",
                summary=summary[:300],
                body=srv,
                tags=tags,
                source="scrape_ideas_deep",
                relevance=1.0
            )
            print(f"【手動 / MANUAL】    ✅ 保存完了: {name} (カテゴリ: {cat})", flush=True)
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
