import sys
import os

# Add core to path
_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_DIR, "core"))

from orchestrator import run, needs_deep_reasoning

def test_intent():
    inputs = [
        "https://note.com/quick_magpie1559/n/n332e481f9599 を要約して",
        "このサイトの内容を教えて https://google.com",
        "箇条書きでまとめて http://example.com",
        "最新のAIニュースについて"
    ]
    for inp in inputs:
        deep = needs_deep_reasoning(inp)
        print(f"Input: {inp}")
        print(f"  Needs Deep Reasoning: {deep}")

if __name__ == "__main__":
    print("--- Intent Pattern Test ---")
    test_intent()
