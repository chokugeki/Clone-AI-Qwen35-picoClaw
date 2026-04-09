import sys
import os

# Add core dir to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'core'))
from orchestrator import _apply_engine_config

_apply_engine_config("1-bit LLM (BitNet)")
print("Config reapplied.")
