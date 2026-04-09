#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Sato Clone Organization - Social Media Search Module
X (Twitter) / Reddit / 一般Webからの情報収集を行う。

Agent-Reachは診断ツールであり直接検索APIを持たないため、
以下の戦略で情報を収集する:
  1. Jina Reader (r.jina.ai) で任意URLをMarkdown化
  2. Nitter (Twitter代替フロントエンド) 経由のX検索
  3. Reddit JSON API (公開エンドポイント)
  4. フォールバック: Gemini API の grounding で Web 検索
"""

import os
import json
import urllib.request
import urllib.parse
import time
from datetime import datetime

_UA = "SatoClone/1.0 (Autonomous Research Agent)"
_JINA_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

# ==============================================================================
# Jina Reader (任意URL → Markdown)
# ==============================================================================

def read_url_via_jina(url: str, timeout: int = 30) -> str:
    """Jina Reader経由で任意のURLをMarkdownテキストとして取得する"""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    jina_url = f"https://r.jina.ai/{url}"
    req = urllib.request.Request(
        jina_url,
        headers={"User-Agent": _JINA_UA, "Accept": "text/plain"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8")[:8000]  # 8KB上限
    except Exception as e:
        return f"[Jina Reader エラー] {url}: {e}"


# ==============================================================================
# Reddit 検索 (JSON API - 認証不要)
# ==============================================================================

def search_reddit(query: str, limit: int = 10, sort: str = "relevance", time_filter: str = "week") -> str:
    """
    Reddit の公開 JSON API でサブレディット横断検索を行う。
    認証不要。レート制限あり (1リクエスト/2秒)。
    """
    encoded_query = urllib.parse.quote(query)
    url = (
        f"https://www.reddit.com/search.json"
        f"?q={encoded_query}&sort={sort}&t={time_filter}&limit={limit}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": _UA})

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        posts = data.get("data", {}).get("children", [])
        if not posts:
            return f"[Reddit] 「{query}」に関する投稿が見つかりませんでした。"

        results = []
        for post in posts[:limit]:
            p = post.get("data", {})
            title = p.get("title", "No Title")
            subreddit = p.get("subreddit_name_prefixed", "r/unknown")
            score = p.get("score", 0)
            num_comments = p.get("num_comments", 0)
            upvote_ratio = p.get("upvote_ratio", 0)
            permalink = f"https://reddit.com{p.get('permalink', '')}"
            selftext = p.get("selftext", "")
            if not selftext and p.get("url"):
                selftext = f"[Link Post] {p.get('url')}"
            
            created_utc = p.get("created_utc", 0)
            created_str = datetime.utcfromtimestamp(created_utc).strftime("%Y-%m-%d") if created_utc else "不明"

            results.append(
                f"**{title}**\n"
                f"  サブレディット: {subreddit} | スコア: {score} | 承認率: {int(upvote_ratio*100)}% | コメント: {num_comments} | 日付: {created_str}\n"
                f"  URL: {permalink}\n"
                f"  {selftext[:800]}{'...' if len(selftext) > 800 else ''}\n"
            )

        header = f"[Reddit検索結果] 「{query}」 (上位{len(results)}件, {time_filter}間)\n"
        return header + "\n".join(results)

    except urllib.error.HTTPError as e:
        if e.code == 429:
            return f"[Reddit] レート制限中。しばらくお待ちください。"
        return f"[Reddit エラー] HTTP {e.code}: {e.reason}"
    except Exception as e:
        return f"[Reddit エラー] {e}"


# ==============================================================================
# X (Twitter) 検索
# ==============================================================================

def search_twitter(query: str, limit: int = 10) -> str:
    """
    X (Twitter) の検索を行う。
    戦略:
      1. Nitter (代替フロントエンド) 経由でスクレイピング
      2. 失敗時は Jina Reader で Twitter 検索ページを読む
      3. 最終フォールバック: 検索不可メッセージ
    """
    # 戦略1: 複数のNitterインスタンスを試す (アクティブなものを優先)
    nitter_instances = [
        "nitter.privacydev.net",
        "nitter.poast.org",
        "nitter.unixfox.eu",
        "nitter.woodland.cafe",
        "nitter.no-logs.com",
        "nitter.rawbit.ninja",
    ]
    
    encoded_query = urllib.parse.quote(query)
    
    success_result = None
    for instance in nitter_instances:
        try:
            # 検索ページURLの構築 (f=tweets で最新/人気ツイート)
            url = f"https://{instance}/search?f=tweets&q={encoded_query}"
            result = read_url_via_jina(url, timeout=12) # 少しタイムアウトを短くして回転を速める
            
            if result and not result.startswith("[Jina Reader エラー]") and len(result) > 200:
                # 「Verifying your browser」などのボット対策ページを弾く
                if "Verifying your browser" in result or "Checking if the site connection is secure" in result:
                    continue
                
                # 正常な結果（ある程度の長さがある）が得られたら採用
                if "Twitter Search" in result or "Nitter" in result or "tweets" in result.lower():
                    return f"[X/Twitter検索結果] 「{query}」 (via {instance})\n{result[:5000]}"
        except Exception:
            continue
    
    # 戦略2: Jina Reader で直接 twitter.com / x.com を読む (認証壁に当たる可能性高いが最後の手)
    try:
        twitter_search_url = f"https://x.com/search?q={encoded_query}&src=typed_query&f=live"
        result = read_url_via_jina(twitter_search_url, timeout=15)
        if result and not result.startswith("[Jina Reader エラー]") and len(result) > 200:
            return f"[X/Twitter検索結果] 「{query}」 (via Jina/x.com)\n{result[:4000]}"
    except Exception:
        pass

    # 戦略3: フォールバック - 検索不可
    return (
        f"[X/Twitter] 「{query}」の直接検索に失敗しました。\n"
        f"全Nitterインスタンスがダウンしているか、レート制限がかかっています。\n"
        f"代替手段として Web 検索 grounding を利用してください。"
    )


# ==============================================================================
# 統合検索インターフェース
# ==============================================================================

def search_social(query: str, platforms: list[str] = None) -> dict:
    """
    指定されたプラットフォームでソーシャルメディア検索を実行する。

    Args:
        query: 検索クエリ
        platforms: ["twitter", "reddit"] 等。Noneの場合は全部。

    Returns:
        {"twitter": "結果テキスト", "reddit": "結果テキスト", ...}
    """
    if platforms is None:
        platforms = ["reddit", "twitter"]

    results = {}

    for platform in platforms:
        if platform == "reddit":
            results["reddit"] = search_reddit(query)
            time.sleep(2)  # レート制限対策
        elif platform in ("twitter", "x"):
            results["twitter"] = search_twitter(query)
            time.sleep(1)
        else:
            results[platform] = f"[未対応プラットフォーム] {platform}"

    return results


# ==============================================================================
# CLI テスト
# ==============================================================================

if __name__ == "__main__":
    import sys

    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "AI agent 2026"

    print(f"=== ソーシャルメディア検索テスト ===")
    print(f"クエリ: {query}\n")

    print("--- Reddit ---")
    reddit_result = search_reddit(query, limit=3)
    print(reddit_result)

    print("\n--- Twitter/X ---")
    twitter_result = search_twitter(query)
    print(twitter_result[:2000])

    print("\n--- 統合検索 ---")
    all_results = search_social(query)
    for platform, text in all_results.items():
        print(f"\n[{platform}] {len(text)} chars")
