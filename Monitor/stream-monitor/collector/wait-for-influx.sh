# Copyright 2022 Adobe. All rights reserved.
# This file is licensed to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License. You may obtain a copy
# of the License at http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
# OF ANY KIND, either express or implied. See the License for the specific language
# governing permissions and limitations under the License.
#!/bin/sh
set -eu

# Sync time first (critical for authentication)
if [ -f /app/sync-time.sh ]; then
    sh /app/sync-time.sh
fi

URL="${INFLUX_URL:-http://influxdb:8086}"
echo "Waiting for Influx at $URL/health ..."
for i in $(seq 1 60); do
  if curl -fsS "$URL/health" | grep -q '"status":"pass"'; then
    echo "Influx is healthy. Starting collector."
    exec python collector.py
  fi
  echo "Not ready yet ($i)..."
  sleep 2

done
echo "Influx did not become healthy in time."
exit 1
