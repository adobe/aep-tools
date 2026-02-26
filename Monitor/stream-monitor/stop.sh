# Copyright 2022 Adobe. All rights reserved.
# This file is licensed to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License. You may obtain a copy
# of the License at http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
# OF ANY KIND, either express or implied. See the License for the specific language
# governing permissions and limitations under the License.
#!/bin/bash
# Stop script for metrics-stack

set -e

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=========================================="
echo "Stopping Metrics Stack"
echo "=========================================="
echo ""

cd "$PROJECT_DIR"

# Stop compose containers (InfluxDB, AEP Collector)
podman compose down

# Stop Grafana (started manually in start.sh)
echo "Stopping Grafana..."
podman stop grafana 2>/dev/null || true
podman rm grafana 2>/dev/null || true

echo ""
echo "✅ All containers stopped"
echo ""
echo "💡 To start again: ./start.sh"
echo ""

