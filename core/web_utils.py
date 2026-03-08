import urllib.request
import urllib.parse
from html.parser import HTMLParser

class SimpleCrawler(HTMLParser):
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.links = []
        self.text_content = []
        self._in_script = False

    def handle_starttag(self, tag, attrs):
        if tag in ["script", "style"]:
            self._in_script = True
        if tag == "a":
            for attr, val in attrs:
                if attr == "href" and val and not val.startswith(("javascript:", "mailto:", "tel:")):
                    full_url = urllib.parse.urljoin(self.base_url, val)
                    if full_url.startswith("http"):
                        self.links.append(full_url)

    def handle_endtag(self, tag):
        if tag in ["script", "style"]:
            self._in_script = False

    def handle_data(self, data):
        if not self._in_script:
            text = data.strip()
            if text:
                self.text_content.append(text)

def crawl_urls(start_url: str, max_depth: int) -> str:
    """指定URLを起点に指定された深度までクロールしてテキストを抽出する"""
    visited = set()
    queue = [(start_url, 1)]
    all_text = []
    
    while queue:
        if not queue: break
        url, current_depth = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                html = resp.read().decode("utf-8", errors="replace")
                
            parser = SimpleCrawler(url)
            parser.feed(html)
            
            # ドキュメントにテキストを追加
            all_text.append(f"--- [URL: {url}] ---")
            all_text.append(" ".join(parser.text_content)[:3000]) # 1ページ3000文字までに制限
            
            # 深度に余裕があればリンクをキューに追加
            if current_depth < max_depth:
                for link in parser.links[:20]: # 1ページあたり20リンクまで
                    if link not in visited:
                        queue.append((link, current_depth + 1))
                        
        except Exception as e:
            all_text.append(f"[エラー] {url}: {e}")
            
    return "\n".join(all_text)
