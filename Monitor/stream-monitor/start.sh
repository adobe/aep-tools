# Copyright 2022 Adobe. All rights reserved.
# This file is licensed to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License. You may obtain a copy
# of the License at http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
# OF ANY KIND, either express or implied. See the License for the specific language
# governing permissions and limitations under the License.
#!/bin/bash
# Startup script for metrics-stack with automatic Podman VM time sync

set -e

PODMAN_VM="AdobeMonitoringVM"
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=========================================="
echo "Starting Metrics Stack with Time Sync"
echo "=========================================="
echo ""

# Check if Podman VM exists, create if not
if ! podman machine list | grep -q "$PODMAN_VM"; then
    echo "📦 Podman VM '$PODMAN_VM' not found"
    echo "🔧 Creating new Podman VM..."
    echo ""
    
    # Create VM with recommended settings
    podman machine init "$PODMAN_VM" \
        --cpus 2 \
        --memory 4096 \
        --disk-size 30
    
    echo "✅ VM created successfully"
    echo ""
    
    # Set as default connection
    echo "🔗 Setting as default Podman connection..."
    podman system connection default "$PODMAN_VM"
    echo "✅ Default connection set"
    echo ""
fi

# Get VM status - check if "Currently running" appears in the line
VM_LINE=$(podman machine list | grep "$PODMAN_VM")
echo "📍 Podman VM: $PODMAN_VM"
echo "📊 Status: $VM_LINE"
echo ""

# Stop VM if running to force time resync
if echo "$VM_LINE" | grep -q "Currently running"; then
    echo "🛑 Stopping Podman VM to sync time..."
    podman machine stop "$PODMAN_VM"
    echo "✅ VM stopped"
    echo ""
    sleep 2
    echo "🚀 Starting Podman VM (time will sync with host)..."
    podman machine start "$PODMAN_VM"
    echo "✅ VM started with fresh time sync"
    echo ""
else
    echo "🚀 Starting Podman VM (time will sync with host)..."
    podman machine start "$PODMAN_VM"
    echo "✅ VM started with fresh time sync"
    echo ""
fi

# Wait a moment for VM to fully initialize
echo "⏳ Waiting for VM to initialize..."
sleep 3
echo ""

# Start the compose stack
echo "🐳 Starting containers..."
cd "$PROJECT_DIR"

# Start InfluxDB and AEP Collector with compose
# Note: Grafana may fail with podman-compose, we'll start it manually
podman compose up -d --build || echo "⚠️  Some containers failed to start (expected for Grafana)"

# Grafana has issues with podman-compose volumes, start it manually
echo ""
echo "🔧 Starting Grafana manually..."
if podman ps -a | grep -q "grafana"; then
    podman rm -f grafana >/dev/null 2>&1 || true
fi

podman run -d \
  --name grafana \
  -p 3000:3000 \
  --env-file .env \
  -v ./grafana/provisioning/datasources:/etc/grafana/provisioning/datasources:Z \
  -v ./grafana/provisioning/dashboards:/etc/grafana/provisioning/dashboards:Z \
  -v ./grafana/provisioning/alerting:/etc/grafana/provisioning/alerting:Z \
  -v ./grafana/dashboards:/var/lib/grafana/dashboards:Z \
  --network metrics-stack_compose_default \
  docker.io/grafana/grafana:11.2.0 >/dev/null 2>&1

echo "✅ Grafana started"
echo ""

# Wait a moment for services to start
sleep 3

echo ""
echo "=========================================="
echo "✅ Metrics Stack Started Successfully!"
echo "=========================================="
echo ""
echo "📊 Services:"
echo "   - InfluxDB:  http://localhost:8086"
echo "   - Grafana:   http://localhost:3000"
echo ""
echo "📝 View logs:"
echo "   podman compose logs -f aep-collector"
echo ""
echo "🛑 Stop:"
echo "   podman compose down"
echo ""

