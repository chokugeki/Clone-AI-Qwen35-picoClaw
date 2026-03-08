import sys
sys.path.insert(0, 'core')
import orchestrator

resp, tracker = orchestrator.run('MCPとAPIは何の略で、どういう相関関係がありますか？', ai_engine='Local Qwen2.5 (3B)')
print("RESPONSE:", resp)
print("COST:", tracker.summary())
