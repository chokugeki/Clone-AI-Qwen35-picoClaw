import subprocess

# テスト用の複数行メッセージ
msg = "Line1\nLine2\nLine3"

# /tmp/test_msg.txt に書き出す
subprocess.run(
    ["docker", "exec", "-i", "sato-picoclaw-core", "sh", "-c", "cat > /tmp/test_msg.txt"],
    input=msg, text=True, capture_output=True
)

# sh -c で cat を展開して PicoClaw に渡すテスト
result = subprocess.run(
    [
        "docker", "exec", "sato-picoclaw-core",
        "sh", "-c",
        "picoclaw agent -m \"$(cat /tmp/test_msg.txt)\""
    ],
    capture_output=True, text=True
)

print("RC:", result.returncode)
print("STDOUT:", repr(result.stdout))
print("STDERR:", repr(result.stderr))
