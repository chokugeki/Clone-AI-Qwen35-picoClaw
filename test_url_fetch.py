import sys
import os

# Add core to path
_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_DIR, "core"))

from orchestrator import fallback_web_search

def test_url_fetch():
    url = "http://example.com"
    print(f"Testing direct fetch for: {url}")
    result = fallback_web_search(url)
    print("Result Snippet:")
    print(result[:500])
    
    if "Example Domain" in result:
        print("\n✅ SUCCESS: Content from example.com was fetched directly!")
    else:
        print("\n❌ FAILURE: Could not find expected content.")

if __name__ == "__main__":
    test_url_fetch()
