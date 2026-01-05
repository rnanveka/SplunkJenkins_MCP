# Webex Infrastructure - Jenkins & Splunk Metrics Demo

## Overview

This project collects build metrics from **Jenkins** and **Splunk**, formats them, and sends reports to **Webex** (rooms or individuals).

---

## Data Flow Diagram

```
┌─────────────────┐     ┌─────────────────┐
│    Jenkins API  │     │   Splunk API    │
│  (build data)   │     │  (build logs)   │
└────────┬────────┘     └────────┬────────┘
         │                       │
         ▼                       ▼
┌─────────────────┐     ┌─────────────────┐
│ JenkinsBuilds   │     │ SplunkBuilds    │
│   Collector     │     │   Collector     │
└────────┬────────┘     └────────┬────────┘
         │                       │
         │    Raw Data Dict      │
         ▼                       ▼
┌─────────────────┐     ┌─────────────────┐
│ Jenkins         │     │ Splunk          │
│ Formatter       │     │ Formatter       │
└────────┬────────┘     └────────┬────────┘
         │                       │
         │   Markdown Message    │
         └───────────┬───────────┘
                     ▼
            ┌─────────────────┐
            │ WebexDispatcher │
            │ (sends message) │
            └────────┬────────┘
                     ▼
            ┌─────────────────┐
            │  Webex Rooms /  │
            │  People (email) │
            └─────────────────┘
```

---

## Project Structure

```
webex_infra/
├── collectors/          # Data collection from external APIs
├── core/                # Core logic (dispatcher, formatters)
├── config/              # YAML configuration files
├── scripts/             # Entry point scripts
└── .env                 # Environment variables (secrets)
```

---

## File Breakdown

### 1. Collectors (`collectors/`)

- **`base.py`** - Abstract base class
  - Defines `Collector` interface with `collect()` method
  - All collectors inherit from this

- **`jenkins_builds.py`** - Jenkins data collector
  - Fetches build artifacts from Jenkins API
  - Parses OutFile.txt for build duration
  - Parses bazel_cache.txt for cache hit stats per platform

- **`splunk_builds.py`** - Splunk data collector
  - Queries Splunk for latest build status (make + bazel)
  - Checks Swarm for delta changes
  - Checks Jenkins for error artifacts on failures

**Jenkins Collector Flow:**
```
1. Authenticate with Jenkins (user + API token)
2. Get lastBuild (or specific build number)
3. For each platform (arm, armv, ssp, etc.):
   - Fetch OutFile.txt → parse BUILD_TIME_START/END → calculate duration
   - Fetch bazel_cache.txt → parse cache hit percentage
4. Return dict with all platform metrics
```

**Splunk Collector Flow:**
```
1. Query Splunk for each branch (from splunk_branches.yml)
2. If both make+bazel = SUCCESS → report success
3. If failure:
   - Check Swarm for delta change (Makefile-only change)
   - Check Jenkins for greperror artifact
   - Classify as: Platform Failure or Intermittent
4. Return rows with status per branch
```

---

### 2. Core (`core/`)

- **`dispatcher.py`** - Send messages to Webex
  - Uses Webex REST API
  - Sends markdown to rooms (by roomId) or people (by email)
  - Has retry logic for transient failures

- **`formatters/jenkins.py`** - Format Jenkins data
  - Converts raw metrics dict into fixed-width text table
  - Shows platform, build time, cache %

- **`formatters/splunk.py`** - Format Splunk data
  - Converts raw data into markdown table
  - Shows branch status, avg durations, links to Swarm/Jenkins
  - Adds failure details section at bottom

**Dispatcher Logic:**
```
1. Read channels.yml for enabled rooms/people
2. For each enabled target:
   - POST to Webex API (https://webexapis.com/v1/messages)
   - Retry up to 2 times on 5xx errors
   - Log success/failure
```

---

### 3. Config (`config/`)

- **`sources.yml`** - Platform definitions for Jenkins (arm, armv, ssp, etc.) with artifact paths
- **`channels.yml`** - Webex delivery targets (rooms + people emails). Toggle `enabled: true/false`
- **`splunk_branches.yml`** - Branch list for Splunk queries (fxos_19, fxos_18, cairo)

---

### 4. Scripts (`scripts/`)

- **`send_jenkins_metrics.py`** - Main entry for Jenkins reports
  - Usage: `python send_jenkins_metrics.py FXOS_PB [BUILD_NUMBER]`

- **`send_splunk_reports.py`** - Main entry for Splunk reports
  - Usage: `python send_splunk_reports.py`

---

## Environment Variables (`.env`)

```
# Jenkins
JENKINS_BASE_URL=https://jenkins.service.ntd.ciscolabs.com
JENKINS_USER=your_username
JENKINS_API_TOKEN=your_api_token
JENKINS_JOB_PATH_FXOS_PB=job/FXOS/job/FXOS_PRECOMMIT_BAZEL
JENKINS_JOB_PATH_ASA=job/ASA/job/ASA_PRECOMMIT_BAZEL

# Splunk
SPLUNK_HOST=http://bgl-vms-vm1221:8089
SPLUNK_TOKEN=your_splunk_token

# Swarm (for delta detection)
SWARM_BASE_URL=https://sp4-fp-swarm.cisco.com
SWARM_API_TOKEN=your_swarm_token

# Webex
WEBEX_TOKEN=your_bot_token
```

---

## How to Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Copy .env.example to .env and fill in credentials
cp .env.example .env

# 3. Send Jenkins metrics (latest build)
python scripts/send_jenkins_metrics.py FXOS_PB

# 4. Send Jenkins metrics (specific build)
python scripts/send_jenkins_metrics.py FXOS_PB 11068

# 5. Send Splunk reports
python scripts/send_splunk_reports.py
```

---

## Sample Output (Jenkins)

```
🔧 Jenkins Build Metrics - FXOS_PB
Build #11068

Platform   Build Time   Cache %   Hits / Total
─────────────────────────────────────────────
ARM        12:34        98.5%     14875 / 15030
ARMV       11:22        97.2%     13200 / 13580
SSP        10:45        99.1%     12300 / 12410
...
```

---

## Sample Output (Splunk)

```
📊 Daily Splunk Build Reports
Generated: 2025-12-12 10:30:00 UTC
Branches: 3 | ✅ Success: 1 | ❌ Platform: 1 | ⚠️ Delta: 1 | ⚠️ Intermittent: 0

| Branch   | Make | Bazel | Avg Make Duration | Avg Bazel Duration | Status           | Review  |
|----------|------|-------|-------------------|--------------------|--------------------|---------|
| FXOS_19  | ✅   | ✅    | 02:45:03          | 02:10:20           | ✅ SUCCESS         | CL#1234 |
| FXOS_18  | ✅   | ❌    | 02:30:15          | 01:55:40           | ⚠️ DELTA CHANGE    | CL#5678 |
| CAIRO    | ❌   | ❌    | 01:37:36          | 01:20:31           | ❌ PLATFORM FAILURE | CL#9012 |

---

## ❌ Failure Details

### FXOS_18
- **Bazel Failure**: [View Build](https://jenkins.../job/FXOS-Precommit/28079/)
- **Review**: [CL#5678](https://sp4-fp-swarm.cisco.com/reviews/5678)
- **Error**: `delta (header file added)`

### CAIRO
- **Make Failure**: [View Build](https://jenkins.../job/LINA-Precommit/12345/)
- **Bazel Failure**: [View Build](https://jenkins.../job/LINA-Precommit-Bazel/12346/)
- **Review**: [CL#9012](https://sp4-fp-swarm.cisco.com/reviews/9012)
- **Error**: `UT failed: /workspace/Xpix/target/unittest_x86_64/BUILD.bazel:76:8 Executing genrule...`

---

Legend:
- ✅ SUCCESS: Both make and bazel builds passed
- ⚠️ DELTA CHANGE: Only Makefile changed (no .bazel/BUILD files)
- ❌ PLATFORM FAILURE: Build errors found in Jenkins artifacts
- ⚠️ INTERMITTENT: Build failed but no platform errors detected
```

---

## Adding New Targets

1. **Add a Webex room**: Edit `config/channels.yml`, add roomId, set `enabled: true`
2. **Add a person**: Edit `config/channels.yml`, add email, set `enabled: true`
3. **Add a platform**: Edit `config/sources.yml` under platforms_fxos_pb or platforms_asa
4. **Add a Splunk branch**: Edit `config/splunk_branches.yml`

---

## Technical Deep Dive

### Base Collector Class (`collectors/base.py`)

Abstract base class that all collectors inherit from:

```python
class Collector(ABC):
    def __init__(self, config):
        self.config = config
        self.name = config.get('name')
        self.enabled = config.get('enabled', True)
    
    @abstractmethod
    def collect(self) -> dict:
        """Fetch and return raw data from external source"""
        pass
```

**Why use it?**
- Enforces consistent interface across all collectors
- Makes it easy to add new data sources (just implement `collect()`)
- Enables polymorphism - dispatcher doesn't care which collector it's using

---

### Webex API Overview

**Base URL:** `https://webexapis.com/v1`

**Authentication:** Bearer token in header
```
Authorization: Bearer <WEBEX_TOKEN>
```

**Key Endpoints Used:**

- `POST /messages` - Send a message to a room or person
- `GET /rooms` - List rooms the bot is in
- `GET /people/me` - Get bot's own info (for testing)

---

### Dispatcher (`core/dispatcher.py`)

Handles sending formatted messages to Webex.

**Key Functions:**

- **`send_to_room(room_id, markdown)`**
  - POST to `/messages` with `roomId` + `markdown` body
  - Used for group spaces

- **`send_to_person(email, markdown)`**
  - POST to `/messages` with `toPersonEmail` + `markdown` body
  - Used for direct messages

- **`dispatch(markdown, channels_config)`**
  - Reads enabled targets from config
  - Loops through rooms and people
  - Calls appropriate send function for each

**API Request Example:**
```
POST https://webexapis.com/v1/messages
Headers:
  Authorization: Bearer <token>
  Content-Type: application/json

# Send to room:
Body: { "roomId": "Y2lzY29zcGFyazov...", "markdown": "📊 Report..." }

# Send to person:
Body: { "toPersonEmail": "user@cisco.com", "markdown": "📊 Report..." }
```

**Retry Logic:**
```
1. Send request
2. If 5xx error → wait 1s → retry (max 2 times)
3. If 4xx error → log and fail immediately
4. If success (200) → log and continue
```

---

### API Authentication Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   .env      │     │ Dispatcher  │     │  Webex API  │
│ WEBEX_TOKEN │────▶│ adds Bearer │────▶│ validates   │
└─────────────┘     │ header      │     │ token       │
                    └─────────────┘     └──────┬──────┘
                                               │
                         ┌─────────────────────┘
                         ▼
                    200 OK       → Message sent
                    401 Unauth   → Token expired/invalid
                    429 Rate     → Too many requests
```

---

### External APIs Summary

- **Jenkins** (`https://jenkins.service.ntd.ciscolabs.com`)
  - Auth: Basic Auth (user + API token)
  - Fetches: Build artifacts (OutFile.txt, bazel_cache.txt)

- **Splunk** (`http://bgl-vms-vm1221:8089`)
  - Auth: Bearer token
  - Fetches: Build status, durations via SPL queries

- **Swarm** (`https://sp4-fp-swarm.cisco.com`)
  - Auth: Bearer token
  - Fetches: Review details, file changes (delta detection)

- **Webex** (`https://webexapis.com/v1`)
  - Auth: Bearer token
  - Sends: Formatted markdown messages to rooms/people
