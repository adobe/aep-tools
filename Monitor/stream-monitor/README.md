# 📊 Adobe Experience Platform Metrics Stack

A comprehensive monitoring solution for Adobe Experience Platform (AEP) that collects, stores, and visualizes real-time metrics including streaming segmentation and data ingestion performance.

[![License: Apache2.0](https://img.shields.io/badge/License-Apache2.0-yellow.svg)](https://opensource.org/licenses/Apache2.0)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker)](https://docs.docker.com/compose/)
[![Podman](https://img.shields.io/badge/Podman-Compatible-892CA0?logo=podman)](https://podman.io/)

---

## 🎯 Features

### Real-Time Metrics Collection
- ✅ **Streaming Segmentation**: Profile qualification/disqualification metrics per segment
- ✅ **Global Streaming RPS**: Minute-level requests per second tracking across all datasets
- ✅ **Per-Dataset RPS**: Individual RPS metrics for profile-enabled streaming datasets only
- ✅ **Intelligent Dataset Discovery**: Automatic discovery via FlowSpec API with Profile filtering

### Flexible Authentication
- 🔐 **Manual Bearer Token**: Quick setup with Adobe UI token
- 🔐 **OAuth Server-to-Server**: Modern authentication with automatic token refresh
- 🔐 **JWT Service Account**: Legacy authentication support (deprecated by Adobe)

### Powerful Visualization
- 📈 **Grafana Dashboard**: Pre-built dashboard with dynamic filtering
- 🎛️ **Dataset Filtering**: Filter RPS metrics by specific profile-enabled datasets
- 🎯 **Segment Filtering**: Filter segmentation metrics by specific audience segments
- 🏷️ **Simplified Legends**: Clean legends showing only dataset/segment IDs (no clutter)
- ⏱️ **Flexible Time Ranges**: View data from minutes to days
- 📊 **Multiple Metric Types**: Qualified/disqualified profiles, timers, global/per-dataset RPS

### Built-in Alerting
- 🚨 **Pre-Configured Alerts**: Ready-to-use alert for zero qualifications
- 📧 **Email Notifications**: SMTP integration for email alerts
- 🔔 **Multi-Channel Support**: Slack, PagerDuty, Teams, Webhook, and 20+ integrations
- ⚙️ **Customizable**: Add unlimited custom alerts via UI or configuration files
- 📊 **Alert History**: Track all triggered alerts and their states

### Robust Architecture
- 🐳 **Containerized**: Fully containerized with Docker/Podman
- ♻️ **Auto-Retry**: Automatic token refresh and error recovery
- ⏰ **Time Sync**: Built-in time synchronization for accurate metrics
- 🔄 **Continuous Collection**: Automated hourly metric collection
- 📦 **InfluxDB**: High-performance time-series database storage

---

## 🏗️ Architecture

```
┌─────────────────────┐
│  Adobe Experience   │
│     Platform API    │
└──────────┬──────────┘
           │ HTTPS
           ↓
┌─────────────────────┐
│   AEP Collector     │  ← Python app (automatic token refresh)
│  - Segment Discovery│
│  - Dataset Discovery│  (FlowSpec-first approach)
│  - Metrics Fetching │
│  - Data Transform   │
└──────────┬──────────┘
           │
           ↓
┌───────────────────────┐
│     InfluxDB          │  ← Time-series database
│   (aep_metrics)       │
│(aep_ingestion_metrics)│
└──────────┬────────────┘
           │
           ↓
┌─────────────────────┐
│      Grafana        │  ← Visualization & dashboards
│  - AEP Overview     │
│  - Dataset Filtering│
│  - Segment Filtering│
└─────────────────────┘
```

### Data Flow
1. **Segment Discovery**: Collector fetches all streaming segments from AEP Audience API
2. **Dataset Discovery**: Collector discovers streaming datasets via optimized FlowSpec-first approach:
   - Query streaming FlowSpecs (~78 flowSpecs)
   - Single API call for flows (all flowSpecIds + 24h time filter)
   - Extract dataset IDs from active flows
   - **Filter by Profile status** (only profile-enabled datasets)
3. **Metrics Collection**: 
   - Segmentation metrics for all segments (batched in chunks of 10)
   - Global RPS metrics (all datasets combined)
   - Per-dataset RPS metrics (only profile-enabled datasets)
4. **Storage**: Writes data points to InfluxDB with tags (metric, segmentId, datasetId, org, sandbox)
5. **Visualization**: Grafana displays simplified legends (only IDs) with dynamic filters

---

## 📋 Prerequisites

### Required Software
- **Podman** (recommended) or **Docker** with Compose
- **macOS**, **Linux**, or **Windows with WSL2**
- **Adobe Experience Platform** account with API access
- **Minimum 4GB RAM**, **2 CPU cores**

### Installing Podman

#### macOS (Homebrew)

```bash
# Install Podman
brew install podman
brew install podman-compose

# Verify installation
podman --version
podman-compose --version

# The start script will automatically create a VM named "AdobeMonitoringVM"
# when you first run it, or you can create it manually:
podman machine init AdobeMonitoringVM --cpus 2 --memory 4096 --disk-size 30
podman machine start AdobeMonitoringVM
podman system connection default AdobeMonitoringVM
```

**Note**: Podman uses a lightweight Linux VM on macOS. The `start.sh` script will automatically:
- Create the VM if it doesn't exist
- Restart the VM on each run to sync time with your host (prevents authentication issues)
- Set it as the default connection

#### Linux

```bash
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install -y podman podman-compose

# Fedora/RHEL
sudo dnf install -y podman podman-compose

# Verify installation
podman --version
podman-compose --version
```

#### Windows (WSL2)

Follow the Linux instructions above after installing WSL2.

### Using Docker Instead

If you prefer Docker:

```bash
# macOS (Homebrew)
brew install --cask docker

# Or download Docker Desktop from: https://www.docker.com/products/docker-desktop

# Replace 'podman' with 'docker' in all commands
# Example: docker compose up -d
```

### Adobe AEP Requirements
- Access to Adobe Experience Platform
- API credentials (one of):
  - Manual Bearer Token from AEP UI
  - OAuth Server-to-Server credentials
  - JWT Service Account credentials (legacy)
- Permissions: Read access to Observability API and Segment API

---

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone <your-repo-url>
cd metrics-stack_compose
```

### 2. Configure Environment

Copy the example environment file:

```bash
cp env.example .env
```
or 
Edit `.env` with your credentials:

```bash
# Required - Adobe Experience Platform Configuration
AEP_API_URL=https://platform.adobe.io/data/infrastructure/observability/insights/metrics
AEP_ORG_ID=your_org_id@AdobeOrg
AEP_API_KEY=your_api_key
AEP_SANDBOX=your-sandbox-name

# Authentication - Choose ONE method:

# Option 1: Manual Bearer Token (Easiest - recommended for testing)
AEP_BEARER_TOKEN=your_bearer_token_from_aep_ui

# Option 2: OAuth Server-to-Server (Recommended for production)
#AEP_CLIENT_ID=your_oauth_client_id
#AEP_CLIENT_SECRET=your_oauth_client_secret

# Option 3: JWT Service Account (Legacy - deprecated by Adobe)
#AEP_TECHNICAL_ACCOUNT_ID=your_technical_account_id
#AEP_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----"

# Metrics to Collect (add more as needed)
AEP_METRIC_NAME=timeseries.profileservice.streaming.segmentation.segment.profiles.qualified
AEP_METRIC_NAME_2=timeseries.profileservice.streaming.segmentation.segment.timers.profiles.disqualified
AEP_METRIC_NAME_3=timeseries.profileservice.streaming.segmentation.segment.profiles.disqualified
AEP_METRIC_NAME_4=timeseries.profileservice.streaming.segmentation.segment.timers.profiles.qualified
AEP_METRIC_NAME_5=adobe.aep.dataflow.cdp.request.rps

# Optional - Segment Discovery (recommended: true)
AEP_DISCOVER_SEGMENTS=true

# InfluxDB Configuration
DOCKER_INFLUXDB_INIT_MODE=setup
DOCKER_INFLUXDB_INIT_USERNAME=admin
DOCKER_INFLUXDB_INIT_PASSWORD=your_secure_password
DOCKER_INFLUXDB_INIT_ORG=EMEACESA-org
DOCKER_INFLUXDB_INIT_BUCKET=metrics
DOCKER_INFLUXDB_INIT_RETENTION=30d
DOCKER_INFLUXDB_INIT_ADMIN_TOKEN=your_influxdb_token

# Grafana Configuration
GF_SECURITY_ADMIN_USER=admin
GF_SECURITY_ADMIN_PASSWORD=your_grafana_password
```

### 3. Make Startup Scripts Executable

```bash
chmod +x start.sh stop.sh
```

### 4. Start the Stack

```bash
./start.sh
```

This will:
- ✅ Create Podman VM "AdobeMonitoringVM" if it doesn't exist (auto-configured)
- ✅ Restart Podman VM to sync time with host (fixes time drift)
- ✅ Start InfluxDB
- ✅ Start Grafana
- ✅ Start AEP Collector
- ✅ Begin collecting metrics

**First-time run**: The script will automatically create and configure the Podman VM for you. This takes about 30-60 seconds.

### 5. Access Services

| Service | URL | Default Credentials |
|---------|-----|---------------------|
| **Grafana** | http://localhost:3000 | admin / (from .env) |
| **InfluxDB** | http://localhost:8086 | admin / (from .env) |

### 6. View Dashboards

1. Open Grafana: http://localhost:3000
2. Login with your credentials
3. Navigate to: **Dashboards** → **AEP — Overview**
4. Use the dropdown selectors:
   - **Dataset**: Filter per-dataset RPS by specific datasets (or select "All")
   - **Segment**: Filter segmentation metrics by specific segments (or select "All")
5. View your metrics! 📊

---

## 📊 Available Metrics

### Streaming Segmentation (Hourly Granularity)
- `timeseries.profileservice.streaming.segmentation.segment.profiles.qualified`
- `timeseries.profileservice.streaming.segmentation.segment.profiles.disqualified`
- `timeseries.profileservice.streaming.segmentation.segment.timers.profiles.qualified`
- `timeseries.profileservice.streaming.segmentation.segment.timers.profiles.disqualified`

### Streaming Ingestion RPS (Minute Granularity)
- `adobe.aep.dataflow.cdp.request.rps` - Global requests per second (all datasets)
- `adobe.aep.dataflow.cdp.request.rps` (with `datasetId` tag) - Per-dataset RPS breakdown


### Adding Custom Metrics

To add more metrics, edit `.env`:

```bash
AEP_METRIC_NAME_6=your.custom.metric.name
AEP_METRIC_NAME_7=another.metric.name
# Continue up to AEP_METRIC_NAME_99
```

Then restart:

```bash
./start.sh
```

---

## 🔐 Authentication Guide

### Method 1: Manual Bearer Token (Easiest)

**Best for**: Testing, development, short-term use

**Setup**:
1. Login to Adobe Experience Platform UI
2. Open Developer Console (F12)
3. Go to Network tab
4. Make any API call (e.g., view segments)
5. Find request, copy `Authorization: Bearer <token>`
6. Add to `.env`:
   ```bash
   AEP_BEARER_TOKEN=eyJhbGc...
   ```

**Pros**: 
- ✅ Instant setup
- ✅ No configuration needed

**Cons**: 
- ❌ Expires after ~8 hours
- ❌ Manual token refresh required

---

### Method 2: OAuth Server-to-Server (Recommended)

**Best for**: Production, long-term use, automated systems

**Setup**:
1. Go to Adobe Developer Console: https://developer.adobe.com/console
2. Create or select your project
3. Add "Adobe Experience Platform API"
4. Configure OAuth Server-to-Server
5. Copy credentials to `.env`:
   ```bash
   AEP_CLIENT_ID=your_client_id
   AEP_CLIENT_SECRET=your_client_secret
   # Remove or comment out AEP_BEARER_TOKEN
   ```

**Pros**: 
- ✅ Automatic token refresh
- ✅ Long-lived credentials
- ✅ Production-ready
- ✅ Adobe's recommended method

**Cons**: 
- ❌ Requires Adobe Developer Console access
- ❌ Initial setup more complex

---

### Method 3: JWT Service Account (Legacy)

**⚠️ Deprecated by Adobe** - Will be removed in 2025

Only use if you have existing JWT credentials.

---

## 📈 Dashboard Guide

### AEP Overview Dashboard

The main dashboard includes **two independent dropdown selectors** at the top:

#### 🎛️ Dropdown Selectors

1. **Dataset Selector**
   - Filters the **Per-Dataset RPS** panel
   - Shows all discovered streaming datasets
   - Select "All" to see all datasets (default)
   - Select specific dataset(s) for focused analysis
   - **Does NOT affect** segmentation panels

2. **Segment Selector**
   - Filters **all segmentation panels**
   - Shows all discovered audience segments
   - Select "All" to see combined metrics
   - Select specific segment for detailed view
   - **Does NOT affect** RPS panels

#### 📊 Dashboard Panels

**1. Global Streaming RPS** (Top Panel)
- **Minute-level** requests per second across all datasets
- **Not filtered** by any selector
- Shows overall ingestion performance
- Recommended time range: Last 1 hour to 24 hours

**2. Per-Dataset Streaming RPS** (Middle Panel)
- **Minute-level** RPS breakdown by individual datasets
- **Filtered by Dataset selector**
- Shows legend with mean/last/max per dataset
- Multi-line graph with one line per dataset
- Recommended time range: Last 1 hour to 24 hours

**3. Segmentation Metrics** (Bottom Panels)
- **Hourly** segment qualification metrics
- **Filtered by Segment selector**
- Multiple visualizations:
  - Qualified vs Disqualified timeline
  - Individual metric graphs (Qualified, Disqualified, Timers)
  - Summary statistics
- Recommended time range: Last 24 hours to 7 days

### Using the Filters

**To analyze a specific dataset:**
1. Click **"Dataset"** dropdown at the top
2. Select a specific dataset (or leave as "All")
3. Only the **Per-Dataset RPS** panel updates

**To analyze a specific segment:**
1. Click **"Segment"** dropdown at the top
2. Select a specific segment (or leave as "All")
3. All **segmentation panels** update (bottom of dashboard)

**Both selectors are independent** - you can filter by dataset AND segment simultaneously.

### Simplified Legends

All dashboard panels now display **clean, simplified legends**:

- **Per-Dataset RPS**: Legend shows only **dataset IDs** (e.g., `64b6974399032c1ca90e6724`)
- **Segmentation panels**: Legend shows only **segment IDs** (e.g., `0080938b-d666-4650-bb25-67bb96c857d3`)
- **No clutter**: Removed sandbox names, org IDs, measurement names from legends for better readability

This makes it easy to identify specific datasets and segments at a glance without extra noise.

### Time Range Selection

Click the time picker (top right) to select:
- **Last 5 minutes** - Real-time RPS monitoring
- **Last 1 hour** - Recommended for RPS analysis
- **Last 24 hours** - Overview of daily patterns
- **Last 7 days** - Weekly trends
- **Custom range** - Specific date/time periods

---

## 🚨 Alerting & Notifications

The stack includes **built-in Grafana alerting** to notify you when metrics fall outside expected ranges. Alerts are fully configured and ready to use.

### Pre-Configured Alerts

#### 1. **Qualified Profiles = 0 Alert**

**What it monitors**: Detects when profile qualifications drop to zero  
**Trigger condition**: No profiles qualified in the last hour  
**Evaluation**: Checks every 5 minutes over a 2-hour window  
**Alert after**: 15 minutes of zero qualifications  
**Notification**: Email (when configured)

**Alert Details**:
- **Metric**: `timeseries.profileservice.streaming.segmentation.segment.profiles.qualified`
- **Query**: Aggregates hourly sum of qualified profiles
- **Threshold**: `<= 0`
- **Use case**: Detect segmentation issues, data ingestion problems, or flow disruptions

**Alert Rule Location**: `grafana/provisioning/alerting/alert_rules.yaml`

### Email Notification Setup

Configure SMTP settings in your `.env` file to receive email alerts:

```bash
# Enable Email Alerts
GF_SMTP_ENABLED=true
GF_SMTP_HOST=smtp.gmail.com:587
GF_SMTP_USER=your-email@gmail.com
GF_SMTP_PASSWORD=your-app-password
GF_SMTP_FROM_ADDRESS=grafana-alerts@your-domain.com
```

**Email Configuration Location**: `grafana/provisioning/alerting/alert_resources.yaml`

Update the contact point email address:
```yaml
contactPoints:
  - orgId: 1
    name: email
    receivers:
      - uid: email_receiver
        type: email
        settings:
          addresses: your-team@your-domain.com  # Change this
```

### Supported Notification Channels

Grafana supports multiple notification channels beyond email:

- **Email** (pre-configured)
- **Slack** - Webhook integration
- **PagerDuty** - Incident management
- **Microsoft Teams** - Teams webhook
- **Webhook** - Custom HTTP endpoints
- **Discord** - Community notifications
- **Telegram** - Instant messaging
- And 20+ other integrations

### Adding Custom Alerts

You can add unlimited custom alerts for your specific monitoring needs:

#### Method 1: Via Grafana UI (Recommended for beginners)

1. Open Grafana: http://localhost:3000
2. Navigate to **Alerting** → **Alert rules**
3. Click **+ New alert rule**
4. Configure your alert:
   - **Query**: Select your metric and threshold
   - **Condition**: Define when to trigger (e.g., `value > 1000`)
   - **Evaluate**: Set evaluation interval (e.g., every 1m)
   - **For**: Duration before alerting (e.g., 5m)
   - **Contact point**: Choose email or add new channel
5. Click **Save**

#### Method 2: Via Configuration Files (Advanced)

Add new alert rules to `grafana/provisioning/alerting/alert_rules.yaml`:

```yaml
groups:
  - orgId: 1
    name: custom-alerts
    folder: AEP Alerts
    interval: 5m
    rules:
      - uid: high_rps_alert
        title: High RPS Alert - Exceeds 10k req/sec
        condition: C
        data:
          - refId: A
            relativeTimeRange: { from: 600, to: 0 }  # last 10 minutes
            datasourceUid: influxdb-v2
            model:
              query: |
                from(bucket: v.bucket)
                  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
                  |> filter(fn: (r) => r["_measurement"] == "aep_ingestion_metrics")
                  |> filter(fn: (r) => r["_field"] == "value")
                  |> filter(fn: (r) => r["metric"] == "adobe.aep.dataflow.cdp.request.rps")
                  |> aggregateWindow(every: 1m, fn: mean)
          - refId: B
            datasourceUid: __expr__
            model:
              type: reduce
              reducer: max
              expression: A
          - refId: C
            datasourceUid: __expr__
            model:
              type: math
              expression: $B > 10000
        noDataState: NoData
        execErrState: Error
        for: 5m
        annotations:
          summary: "RPS exceeded 10,000 requests per second"
        labels:
          severity: warning
```

### Example Alert Ideas

Here are some useful alerts you can add:

#### 1. **Low RPS Alert**
```
Metric: adobe.aep.dataflow.cdp.request.rps
Condition: < 10 requests/sec for 15 minutes
Use case: Detect data ingestion issues
```

#### 2. **High Disqualification Rate**
```
Metric: segment.profiles.disqualified
Condition: > 1000 disqualifications/hour
Use case: Detect unexpected segment exits
```

#### 3. **Stale Data Alert**
```
Condition: No new data points in 2 hours
Use case: Detect collector or API issues
```

#### 4. **Dataset-Specific RPS Drop**
```
Metric: adobe.aep.dataflow.cdp.request.rps (filtered by datasetId)
Condition: RPS drops 50% from baseline
Use case: Monitor critical datasets
```

### Testing Alerts

To verify your alerts work correctly:

1. **Test Email Configuration**:
   ```bash
   # Check Grafana logs for SMTP connection
   podman logs grafana | grep -i smtp
   ```

2. **Trigger a Test Alert**:
   - Go to **Alerting** → **Alert rules**
   - Select your alert rule
   - Click **⋮** (three dots) → **Evaluate**
   - Check if condition matches

3. **View Alert History**:
   - Navigate to **Alerting** → **Alert history**
   - See all triggered alerts and their states

### Alert States

| State | Icon | Meaning |
|-------|------|---------|
| **Normal** | 🟢 | Metric within acceptable range |
| **Pending** | 🟡 | Condition met, waiting for "for" duration |
| **Alerting** | 🔴 | Alert triggered, notification sent |
| **No Data** | ⚪ | No data available to evaluate |
| **Error** | ⚠️ | Query execution error |

### Managing Alert Fatigue

To avoid too many notifications:

1. **Set appropriate "for" duration**: Wait 5-15 minutes before alerting
2. **Use alert grouping**: Group related alerts together
3. **Configure silences**: Temporarily mute alerts during maintenance
4. **Set notification policies**: Route different alerts to different teams

### Viewing Active Alerts

- **Grafana UI**: http://localhost:3000/alerting/list
- **Dashboard annotations**: Alerts appear as markers on graphs
- **Email**: Receive notifications when configured

### Troubleshooting Alerts

**Alerts not triggering:**
- Check InfluxDB has data: http://localhost:8086
- Verify alert query in Grafana's Explore tab
- Ensure evaluation interval isn't too long

**Emails not sending:**
- Verify SMTP settings in `.env`
- Check Grafana logs: `podman logs grafana | grep -i smtp`
- Test with Gmail app password (not regular password)

**Alert shows "No Data":**
- Verify metric name matches exactly
- Check time range in alert query
- Ensure collector is running and writing data

---

## 🛠️ Operations

### Daily Workflow

**Start Work**:
```bash
cd /path/to/metrics-stack_compose
./start.sh
```

**View Logs**:
```bash
# All services
podman compose logs -f

# Just collector
podman compose logs -f aep-collector

# Last 50 lines
podman compose logs --tail=50 aep-collector
```

**Stop Work**:
```bash
./stop.sh
```

**Restart Single Service**:
```bash
podman compose restart aep-collector
podman compose restart grafana
```

**Rebuild After Code Changes**:
```bash
podman compose up -d --build aep-collector
```

### Monitoring

**Check Service Status**:
```bash
podman compose ps
```

**Check Collector Logs**:
```bash
podman compose logs aep-collector | grep "Loaded\|Wrote\|ERROR"
```

**Verify Data Collection**:
```bash
podman compose logs aep-collector | grep "✅ Wrote"
```

Expected output:
```
[dataset-discovery] ✅ Found 33 unique streaming datasets
[dataset-discovery] Profile-enabled datasets: 29/33
[dataset-discovery] ✅ Final count: 29 profile-enabled streaming datasets
[2025-12-17T13:00:00Z] ✅ Wrote 1891 segmentation points (this call).
[2025-12-17T13:00:01Z] ✅ Wrote 1440 dataflow/RPS points (this call).
[per-dataset-rps] ✅ Wrote 41760 per-dataset RPS points (29 datasets × 1440 points)
[2025-12-17T13:00:05Z] Total wrote 45091 points for window
```

---

## ⚠️ Known Issues & Solutions

### Issue 1: Podman VM Time Drift (macOS)

**Symptom**:
```
[verify] ⚠️  WARNING: System time differs from internet time by 3600s
```

**Cause**: Podman VM clock drifts from host when Mac sleeps/wakes

**Solution 1 (Automatic)**: Use `./start.sh` script
```bash
./start.sh  # Always use this instead of podman compose up
```

**Solution 2 (Manual)**:
```bash
podman machine stop AdobeMonitoringVM
podman machine start AdobeMonitoringVM
cd /path/to/metrics-stack_compose
podman compose up -d
```

**Prevention**: Always use `./start.sh` to start the project

---

### Issue 2: Authentication Errors (401 Unauthorized)

**Symptom**:
```
[auth] ERROR: Unauthorized (401)
```

**Causes & Solutions**:

1. **Bearer Token Expired**:
   ```bash
   # Get new token from AEP UI and update .env
   vim .env  # Update AEP_BEARER_TOKEN
   podman compose restart aep-collector
   ```

2. **OAuth Credentials Invalid**:
   ```bash
   # Verify credentials in Adobe Developer Console
   # Update .env with correct CLIENT_ID and CLIENT_SECRET
   ```

3. **Time Drift** (token validation fails):
   ```bash
   ./start.sh  # Restarts VM and fixes time
   ```

---

### Issue 3: No Data in Grafana

**Possible Causes**:

1. **Filters Not Set**:
   - For RPS panels: Select a dataset in "Dataset" dropdown (or use "All")
   - For segmentation panels: Select a segment in "Segment" dropdown (or use "All")

2. **Collector Not Running**:
   ```bash
   podman compose ps  # Check if aep-collector is Up
   podman compose logs aep-collector  # Check for errors
   ```

3. **Metrics Not Available in Sandbox**:
   ```bash
   podman compose logs aep-collector | grep "400\|Invalid metric"
   ```
   Solution: Remove invalid metrics from `.env`

4. **No Data Collected Yet**:
   - Wait 2-3 minutes for initial backfill
   - Check logs: `podman compose logs aep-collector | grep "Wrote"`

---

### Issue 4: Metric Not Available (400 Error)

**Symptom**:
```
[metrics-400] ERROR: Invalid metric in request: your.custom.metric.name
```

**Cause**: Your AEP sandbox doesn't have this metric enabled, or the metric name is incorrect

**Solution**: Comment out or remove the invalid metric from `.env`:
```bash
#AEP_METRIC_NAME_X=your.custom.metric.name
```

Then restart:
```bash
podman compose restart aep-collector
```

**Note**: The collector automatically handles invalid metrics gracefully and will continue collecting other valid metrics.

---

### Issue 5: Container Build Fails

**Symptom**:
```
Error: failed to build: ...
```

**Solutions**:

1. **Force Clean Build**:
   ```bash
   podman compose build --no-cache aep-collector
   podman compose up -d
   ```

2. **Check Disk Space**:
   ```bash
   podman system df
   podman system prune  # Clean up unused images
   ```

3. **Restart Podman Desktop**:
   - Quit Podman Desktop
   - Restart it
   - Try `./start.sh` again

---

## 📁 Project Structure

```
metrics-stack_compose/
├── collector/
│   ├── collector.py           # Main Python collector application
│   ├── Dockerfile             # Collector container image
│   ├── requirements.txt       # Python dependencies
│   ├── wait-for-influx.sh    # InfluxDB readiness script
│   └── sync-time.sh          # Time synchronization script
│
├── grafana/
│   ├── dashboards/
│   │   └── aep-overview.json        # Main dashboard (with Dataset & Segment selectors)
│   └── provisioning/
│       ├── dashboards/
│       │   └── dashboards.yaml      # Auto-load dashboards
│       └── datasources/
│           └── influxdb.yaml        # InfluxDB connection
│
├── compose.yaml               # Docker/Podman Compose config
├── .env                       # Your configuration (gitignored)
├── env.example               # Example configuration
├── start.sh                  # Startup script (auto VM restart)
├── stop.sh                   # Shutdown script
├── .gitignore               # Git ignore rules
├── README.md                # This file
├── STARTUP_GUIDE.md         # Detailed startup instructions
└── RPS_METRIC_SETUP.md      # RPS metric configuration guide
```

---

## 🔧 Advanced Configuration

### Custom Backfill Period

Edit `.env`:
```bash
BACKFILL_HOURS=48  # Collect last 48 hours on startup (default: 24)
```

### Change Collection Frequency

Edit `collector/collector.py`:
```python
# Line ~1050
schedule.every().hour.at(":05").do(fetch_and_ingest)  # Currently hourly
# Change to:
schedule.every(30).minutes.do(fetch_and_ingest)  # Every 30 minutes
```

### Add Custom Metrics

1. Find metric names from Adobe documentation
2. Add to `.env`:
   ```bash
   AEP_METRIC_NAME_10=your.custom.metric.name
   ```
3. Restart collector

### Segment Discovery Configuration

Disable auto-discovery (use specific segment IDs):
```bash
AEP_DISCOVER_SEGMENTS=false
AEP_SEGMENT_IDS=segment-id-1,segment-id-2,segment-id-3
```

### Dataset Discovery (Per-Dataset RPS)

The collector uses an **optimized FlowSpec-first approach with Profile filtering** to discover streaming datasets:

1. **Step 1**: Query `/flowSpecs` API with `frequency==streaming` filter → Gets total number of streaming flowSpecs
2. **Step 2**: Single API call to `/flows` with all flowSpecIds (comma-separated) + time filter (last 24h) → Returns only active flows
3. **Step 3**: For each flow, extract `targetConnectionIds` and query dataset IDs
4. **Step 4**: Filter by Profile status using Catalog API → Only keep profile-enabled datasets

**Benefits**:
- ⚡ **Fast**: Only 1 API call for flows (instead of many separate calls)
- 🎯 **Efficient**: Only processes active flows from last 24 hours
- 🎯 **Focused**: Only monitors datasets enabled for Real-Time Customer Profile
- 🔄 **Automatic**: Runs hourly at :05 past the hour
- 📊 **Scalable**: Handles 1000s of flows efficiently

**Discovery Logs**:
```
[dataset-discovery] Found 78 streaming flowSpecs
[dataset-discovery] Found 43 flows (active in last 24h)
[dataset-discovery] ✅ Found 33 unique streaming datasets
[dataset-discovery] Step 4: Filtering for profile-enabled datasets...
[dataset-discovery] Profile-enabled datasets: 29/33
[dataset-discovery]     ✗ Excluded: 660eXXXXXXXXXX (DatasetName-not Enabled for Profile)
[dataset-discovery] ✅ Final count: 29 profile-enabled streaming datasets
```

**Profile Filtering**:
The collector automatically filters datasets to only include those with the `unifiedProfile` tag. This ensures you only monitor RPS for datasets that contribute to the Real-Time Customer Profile, reducing noise and improving dashboard clarity.

---

## 🐛 Debugging

### Enable Debug Logging

Edit `collector/collector.py` and add:
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Check InfluxDB Data

1. Open InfluxDB UI: http://localhost:8086
2. Login with credentials from `.env`
3. Go to **Data Explorer**
4. Run query:
   ```flux
   from(bucket: "metrics")
     |> range(start: -1h)
     |> filter(fn: (r) => r._measurement == "aep_metrics")
     |> limit(n: 10)
   ```

### Test Authentication

```bash
cd /path/to/metrics-stack_compose
python3 test_auth.py
```

### Container Shell Access

```bash
podman exec -it aep-collector bash
# Inside container:
python --version
cat /app/collector.py | grep -A 5 "def main"
```

---

## 📊 Performance & Scaling

### Current Limits
- **Segments**: Tested with 128+ segments
- **Datasets**: Tested with 29+ profile-enabled streaming datasets (auto-filtered from 33+ total)
- **Metrics**: Up to 99 concurrent metrics
- **Retention**: 30 days (configurable)
- **Global RPS Data**: 1440 points/day (minute-level)
- **Per-Dataset RPS**: 1440 points/day per profile-enabled dataset (minute-level)
- **Segmentation Data**: 24 points/day per segment (hourly)

### Resource Usage
- **RAM**: ~2GB (500MB per container)
- **CPU**: Minimal (<5% average)
- **Disk**: ~100MB/day (depends on segment count)

### Optimization Tips

1. **Reduce Segment Count**: Filter in AEP discovery query
2. **Increase Retention**: Only keep last 7 days for high-volume
3. **Batch Size**: Adjust segment chunk size in `collector.py`
4. **Collection Frequency**: Reduce from hourly to every 2 hours

---

## 🤝 Contributing

### Development Setup

1. Fork the repository
2. Create a feature branch:
   ```bash
   git checkout -b feature/your-feature
   ```
3. Make changes
4. Test locally:
   ```bash
   ./start.sh
   # Verify metrics collection
   podman compose logs -f aep-collector
   ```
5. Commit and push:
   ```bash
   git add .
   git commit -m "Add: your feature description"
   git push origin feature/your-feature
   ```
6. Create Pull Request

### Code Style

- Python: Follow PEP 8
- Bash: Use shellcheck
- JSON: Validate with jq
- Documentation: Clear, concise, with examples

---

## 📝 License

This project is licensed under the Apache 2.0 License - see the LICENSE file for details.

---

## 🙏 Acknowledgments

- **Adobe Experience Platform** for the Observability API
- **InfluxDB** for time-series data storage
- **Grafana** for beautiful visualizations
- **Podman/Docker** for containerization

---

## 📞 Support

### Common Questions

**Q: Which authentication method should I use?**
A: OAuth Server-to-Server for production, Manual Bearer Token for testing.

**Q: Why are my RPS panels empty?**
A: Check if `AEP_METRIC_NAME_5=adobe.aep.dataflow.cdp.request.rps` is in your `.env`. The collector will automatically discover datasets and collect both global and per-dataset RPS.

**Q: How does dataset discovery work?**
A: The collector uses a FlowSpec-first approach: queries streaming flowSpecs → fetches active flows (last 24h) → extracts dataset IDs → **filters by Profile status**. Only profile-enabled datasets are monitored. Discovery runs hourly at :05.

**Q: Why are some datasets excluded from RPS monitoring?**
A: The collector automatically filters to only include datasets enabled for Real-Time Customer Profile (those with `unifiedProfile` tag). This ensures you only monitor datasets that matter for Profile.

**Q: Can I select multiple datasets in the dashboard?**
A: The Dataset selector is single-select (like Segment). Select "All" to see all datasets, or pick one specific dataset for focused analysis.

**Q: How often does data refresh?**
A: Collector runs hourly, Grafana refreshes every 30 seconds.

**Q: Can I use Docker instead of Podman?**
A: Yes! Just replace `podman compose` with `docker compose`.

**Q: Time drift keeps happening, what do I do?**
A: Always use `./start.sh` instead of `podman compose up`.

---

## 🚀 What's Next?

Recently completed:
- [x] Per-dataset RPS metrics with intelligent discovery
- [x] FlowSpec-first dataset discovery approach
- [x] Profile-enabled dataset filtering (Catalog API integration)
- [x] Dataset selector in Grafana dashboard
- [x] Optimized API calls (single request for all flowSpecs)
- [x] Simplified legends (only show dataset IDs and segment IDs)
- [x] Alerting (Grafana alerts on thresholds)

Planned features:
- [ ] Multi-sandbox support
- [ ] Custom metric formulas and calculations
- [ ] Export reports (PDF/CSV)
- [ ] Kubernetes deployment option
- [ ] Dataset name mapping (friendly names in dashboard)

---

**Happy Monitoring! 📊✨**

If you find this project useful, please give it a ⭐ on GitHub!
