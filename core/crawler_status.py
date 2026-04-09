import json
import os
import time
from datetime import datetime
from typing import Dict, Any

# Cross-platform file locking
try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False
    try:
        import msvcrt
        HAS_MSVCRT = True
    except ImportError:
        HAS_MSVCRT = False

_DIR = os.path.dirname(os.path.abspath(__file__))
STATUS_FILE = os.path.join(_DIR, '..', 'data', 'crawler_status.json')

def _ensure_file():
    os.makedirs(os.path.dirname(STATUS_FILE), exist_ok=True)
    if not os.path.exists(STATUS_FILE):
        with open(STATUS_FILE, 'w', encoding='utf-8') as f:
            json.dump({}, f)

def _lock(f, exclusive=True):
    if HAS_FCNTL:
        lock_type = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        fcntl.flock(f.fileno(), lock_type)
    elif HAS_MSVCRT:
        # msvcrt locking is positional, lock the first byte
        # It's also blocking or non-blocking. default to blocking.
        position = 0
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                break
            except (IOError, OSError):
                time.sleep(0.1)

def _unlock(f):
    if HAS_FCNTL:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    elif HAS_MSVCRT:
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except (IOError, OSError):
            pass

def update_status(job_id: str, crawler_type: str, site: str, total: int, crawled: int, data_bytes: int, tags: Any, status: str = "running", recent_finding: str = None):
    """
    クローラーの進捗を更新します。
    """
    _ensure_file()
    
    try:
        with open(STATUS_FILE, 'r+', encoding='utf-8') as f:
            _lock(f, exclusive=True)
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
            
            tags_count = tags if isinstance(tags, int) else len(tags)
            tag_list = tags if isinstance(tags, list) else []
            
            # 既存のデータを取得
            job_data = data.get(job_id, {})
            recent_findings = job_data.get("recent_findings", [])
            if recent_finding:
                recent_findings.insert(0, recent_finding)
                recent_findings = recent_findings[:5] # 最新5件保持
            
            data[job_id] = {
                "type": crawler_type,
                "site": site,
                "total": total,
                "crawled": crawled,
                "data_bytes": data_bytes,
                "tags_count": tags_count,
                "tag_list": tag_list,
                "recent_findings": recent_findings,
                "status": status,
                "last_updated": datetime.now().isoformat()
            }
            
            # 古い完了済みジョブのクリーンアップ（1時間以上前の "completed" を削除）
            now = datetime.now()
            keys_to_delete = []
            for k, v in data.items():
                if v.get("status") in ("completed", "error"):
                    try:
                        last_upd = datetime.fromisoformat(v.get("last_updated"))
                        if (now - last_upd).total_seconds() > 3600:
                            keys_to_delete.append(k)
                    except ValueError:
                        keys_to_delete.append(k)
            
            for k in keys_to_delete:
                del data[k]
                
            f.seek(0)
            f.truncate()
            json.dump(data, f, ensure_ascii=False, indent=2)
            
            _unlock(f)
    except Exception as e:
        print(f"Failed to update crawler status: {e}")

def get_all_status() -> Dict[str, Any]:
    """すべてのクローラーステータスを取得します"""
    _ensure_file()
    try:
        with open(STATUS_FILE, 'r', encoding='utf-8') as f:
            _lock(f, exclusive=False)
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
            _unlock(f)
            return data
    except Exception:
        return {}

def remove_status(job_id: str):
    """特定のジョブを削除します"""
    _ensure_file()
    try:
        with open(STATUS_FILE, 'r+', encoding='utf-8') as f:
            _lock(f, exclusive=True)
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
            
            if job_id in data:
                del data[job_id]
                f.seek(0)
                f.truncate()
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            _unlock(f)
    except Exception:
        pass
