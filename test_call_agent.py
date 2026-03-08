import sys
import subprocess
sys.path.insert(0, 'core')
import orchestrator
from orchestrator import CostTracker

tracker = CostTracker()
user_message = 'MCPとは何ですか？'

print("--- Testing 'research' agent ---")
res = orchestrator.call_agent('research', 'test prompt', tracker, ai_engine='Local Qwen2.5 (3B)')
print(repr(res))

print("\n--- Testing 'planning' agent ---")
res2 = orchestrator.call_agent('planning', 'test prompt 2', tracker, ai_engine='Local Qwen2.5 (3B)')
print(repr(res2))
