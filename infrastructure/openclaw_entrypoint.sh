#!/bin/sh
# set -e  # もしエラーが出ても停止させない（権限エラー等）

# Copy the mounted config to a writable location
# orchestrator.py writes to config.json
if [ -f /app/config/config.json ]; then
    cp /app/config/config.json /tmp/config.json
elif [ -f /app/config/openclaw.json ]; then
    cp /app/config/openclaw.json /tmp/config.json
fi

# Replace API keys in the temporary config
if [ -f /tmp/config.json ]; then
    sed -i "s/\"apiKey\": \".*\"/\"apiKey\": \"${GLOBAL_API_KEY}\"/" /tmp/config.json
fi

# Ensure .openclaw exists and is writable
mkdir -p /home/node/.openclaw
chmod 777 /home/node/.openclaw

# Copy to final destination
if [ -f /tmp/config.json ]; then
    cp /tmp/config.json /home/node/.openclaw/openclaw.json
    chmod 666 /home/node/.openclaw/openclaw.json
fi


# Fix ownership (ignore failures for read-only mounts)
chown -R node:node /home/node/.openclaw 2>/dev/null || true

# Execute the main command
exec "$@"
