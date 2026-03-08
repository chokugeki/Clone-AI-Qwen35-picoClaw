import sys
import subprocess
sys.path.insert(0, 'core')

with open('/tmp/agent_input_test.txt', 'w', encoding='utf-8') as f:
    f.write("あなたはプロのエンジニアです。こんにちはと言ってください。")

result = subprocess.run(
    ["docker", "exec", "sato-picoclaw-core", "picoclaw", "agent", "-m", "あなたはプロのエンジニアです。こんにちはと言ってください。"],
    capture_output=True,
    text=True
)

print("--- STDOUT ---")
print(repr(result.stdout))
print("\n--- STDERR ---")
print(repr(result.stderr))
