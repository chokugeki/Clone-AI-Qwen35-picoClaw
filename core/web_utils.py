import urllib.parse
from bs4 import BeautifulSoup
import cloudscraper
import time
import re
import xml.etree.ElementTree as ET

USER_AGENT = "SatoClone/1.0 (Autonomous Patrol Agent; +https://github.com/Sato-Clone)"

def get_scraper():
    return cloudscraper.create_scraper(browser={
        'browser': 'chrome',
        'platform': 'windows',
        'desktop': True
    })

def fetch_rss(url: str) -> str:
    """RSS/Atomフィードから最新記事を抽出する"""
    scraper = get_scraper()
    try:
        response = scraper.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
        if response.status_code != 200:
            return f"[警告] {url}: HTTP {response.status_code}"
        
        # XMLをパース
        root = ET.fromstring(response.text)
        
        # RSS 2.0 or Atom の簡易判定
        items = []
        if root.tag.endswith('rss'): # RSS 2.0
            for item in root.findall('.//item')[:10]: # 最新10件
                title = item.find('title').text if item.find('title') is not None else "No Title"
                desc = item.find('description').text if item.find('description') is not None else ""
                link = item.find('link').text if item.find('link') is not None else ""
                # HTMLタグの除去
                desc = BeautifulSoup(desc, "html.parser").get_text(separator=' ', strip=True) if desc else ""
                items.append(f"Title: {title}\nLink: {link}\nSummary: {desc[:500]}\n")
        elif root.tag.endswith('feed'): # Atom
            for entry in root.findall('{http://www.w3.org/2005/Atom}entry')[:10]:
                title = entry.find('{http://www.w3.org/2005/Atom}title').text if entry.find('{http://www.w3.org/2005/Atom}title') is not None else "No Title"
                summary = entry.find('{http://www.w3.org/2005/Atom}summary').text if entry.find('{http://www.w3.org/2005/Atom}summary') is not None else ""
                link_node = entry.find('{http://www.w3.org/2005/Atom}link')
                link = link_node.get('href') if link_node is not None else ""
                summary = BeautifulSoup(summary, "html.parser").get_text(separator=' ', strip=True) if summary else ""
                items.append(f"Title: {title}\nLink: {link}\nSummary: {summary[:500]}\n")
        
        if not items:
            return "[情報] フィードに記事が見つかりませんでした。"
            
        return "\n".join(items)
        
    except Exception as e:
        return f"[エラー] RSS取得失敗 ({url}): {e}"

def fetch_arxiv(query: str) -> str:
    """arXiv APIを使用して論文情報を取得する"""
    base_url = "http://export.arxiv.org/api/query?"
    params = {
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": 5,
        "sortBy": "submittedDate",
        "sortOrder": "descending"
    }
    url = base_url + urllib.parse.urlencode(params)
    return fetch_rss(url) # arXivはAtomフィードを返すので再利用可能

def fetch_huggingface(topic: str) -> str:
    """Hugging Face のブログやモデル情報を簡易的に取得（RSSまたはスクレイピング）"""
    # ブログはRSSがあるのでそちらを優先
    if topic == "blog":
        return fetch_rss("https://huggingface.co/blog/feed.xml")
    
    # モデル検索などはスクレイピング
    url = f"https://huggingface.co/models?search={urllib.parse.quote(topic)}"
    return crawl_urls(url, max_depth=1)

def crawl_urls(start_url: str, max_depth: int) -> str:
    """指定URLを起点に指定された深度までクロールしてテキストを抽出する"""
    visited = set()
    queue = [(start_url, 1)]
    all_text = []
    scraper = get_scraper()
    
    while queue:
        url, current_depth = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        
        # フィード判定
        if url.endswith(('.xml', '.rss', '/feed', '/rss')):
            all_text.append(f"--- [FEED: {url}] ---")
            all_text.append(fetch_rss(url))
            continue
        
        try:
            print(f"DEBUG: Scraping {url} (depth: {current_depth})")
            response = scraper.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
            if response.status_code != 200:
                all_text.append(f"[警告] {url}: HTTP {response.status_code}")
                continue
                
            html = response.text
            soup = BeautifulSoup(html, "html.parser")
            
            # 不要なタグ・クラス・IDを徹底的に除外 (ノイズ除去の強化)
            for noise in soup.select('script, style, header, footer, nav, noscript, aside, form, .sidebar, #sidebar, .header, #header, .footer, #footer, .nav, .menu, .ad, .ads, .social, .breadcrumb, .widget, .comment, .comments, [role="banner"], [role="navigation"], [role="contentinfo"]'):
                noise.extract()
            
            # 本文テキスト抽出
            text_content = soup.get_text(separator=' ', strip=True)
            
            # クリーニング: 連続する空白、機械的な文字列の痕跡、制御文字の除去
            text_content = re.sub(r'\s+', ' ', text_content) # 空白の集約
            text_content = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text_content) # 制御文字
            # 一般的な「〜はこちら」「続きを読む」などのボイラープレートを抑制（抽出はするがAIに送る際を意識）
            
            # ドキュメントにテキストを追加
            all_text.append(f"--- [URL: {url}] ---")
            all_text.append(text_content[:4000]) # 1ページ4000文字までに制限
            
            # 深度に余裕があればリンクをキューに追加
            if current_depth < max_depth:
                links = []
                for a in soup.find_all('a', href=True):
                    href = a['href']
                    if href.startswith('javascript:') or href.startswith('#'):
                        continue
                    try:
                        full_url = urllib.parse.urljoin(url, href)
                        if full_url.startswith("http") and full_url not in visited:
                            if not full_url.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.css', '.js', '.pdf')):
                                links.append(full_url)
                    except:
                        pass
                
                for link in links[:15]:
                    queue.append((link, current_depth + 1))
            
            # レート制限 (エンジニアのエチケット)
            time.sleep(1.5)
                        
        except Exception as e:
            all_text.append(f"[エラー] {url}: {e}")
            
    return "\n".join(all_text)
