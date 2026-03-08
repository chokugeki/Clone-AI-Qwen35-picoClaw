import subprocess
import re

result = subprocess.run(
    ["docker", "exec", "sato-picoclaw-core", "picoclaw", "agent", "-m", "こんにちは"],
    capture_output=True,
    text=True,
    encoding="utf-8"
)

print("--- RAW STDOUT ---")
print(repr(result.stdout))

# PicoClawの出力は "🦞 応答内容\n" または "🦞  応答内容" といった形式になるため、正規表現で削るテスト
clean_text = re.sub(r'(?s).*?🦞\s*(.*?)\s*$', r'\1', result.stdout)
print("\n--- CLEANED ---")
print(repr(clean_text))
