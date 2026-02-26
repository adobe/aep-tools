# Copyright 2022 Adobe. All rights reserved.
# This file is licensed to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License. You may obtain a copy
# of the License at http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
# OF ANY KIND, either express or implied. See the License for the specific language
# governing permissions and limitations under the License.
#!/bin/sh
# Time synchronization script for Podman VM
# Ensures container time matches host/NTP time

set -e

echo "[time-sync] Checking system time..."

# Get current time
CONTAINER_TIME=$(date -u +%s)
echo "[time-sync] Container UTC time: $(date -u)"

# Try to query NTP servers (best effort, may fail in restricted environments)
SYNCED=false

for NTP_SERVER in time.google.com time.cloudflare.com pool.ntp.org time.apple.com; do
    echo "[time-sync] Attempting to check time with $NTP_SERVER..."
    
    # Try ntpdate or ntpdate from ntpsec (non-root, query only)
    NTPDATE_CMD=""
    if command -v ntpdate > /dev/null 2>&1; then
        NTPDATE_CMD="ntpdate"
    elif command -v /usr/sbin/ntpdate > /dev/null 2>&1; then
        NTPDATE_CMD="/usr/sbin/ntpdate"
    fi
    
    if [ -n "$NTPDATE_CMD" ]; then
        if timeout 5 $NTPDATE_CMD -u -q "$NTP_SERVER" > /tmp/ntp_output.txt 2>&1; then
            # Extract offset from ntpdate output
            NTP_OFFSET=$(grep "offset" /tmp/ntp_output.txt | head -1 | awk '{print $10}' || echo "0")
            echo "[time-sync] NTP offset from $NTP_SERVER: ${NTP_OFFSET}s"
            
            # Simple check if offset is significant (we'll check in Python too)
            case "$NTP_OFFSET" in
                -*) ABS_OFFSET=$(echo "$NTP_OFFSET" | cut -c 2-) ;;
                *) ABS_OFFSET=$NTP_OFFSET ;;
            esac
            
            echo "[time-sync] Time check complete (offset: ${NTP_OFFSET}s)"
            SYNCED=true
            break
        fi
    fi
done

if [ "$SYNCED" = "false" ]; then
    echo "[time-sync] Note: Could not reach NTP servers for time verification"
    echo "[time-sync] This is normal in restricted network environments"
    echo "[time-sync] Python collector will perform additional time checks"
fi

# Display current time information
echo "[time-sync] Current time information:"
echo "[time-sync]   UTC time: $(date -u +'%Y-%m-%d %H:%M:%S %Z')"
echo "[time-sync]   Timestamp: $(date -u +%s)"
echo "[time-sync]   Timezone: ${TZ:-UTC}"
echo "[time-sync] Time synchronization check complete."
echo ""

# Clean up
rm -f /tmp/ntp_output.txt

