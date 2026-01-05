git clone <repository-url> fxos-jenkins-webex

# FXOS Jenkins Build Metrics → Webex

Fetch latest Jenkins build artifacts for 9 FXOS platforms, compute build durations (mm:ss) and Bazel cache stats (hits / total / %), then send a structured Markdown table to configured Webex rooms and people.

Single snapshot run produces `runtime/snapshot.json` and dispatches one Webex message. No historical persistence beyond last JSON.

## Platforms
`arm armv ssp smp arsenal wpk fp1k fp3k fp4k` (editable in `config/sources.yml`).

## Setup
```bash
python -m venv .venv
# Jenkins Build Metrics Reporter

Minimal project that fetches Jenkins build metrics (duration and Bazel cache stats) for nine platforms and sends a Markdown table to a Webex room or user.

## Key Files
- `collectors/jenkins_builds.py`: Fetches artifacts and parses metrics.
- `core/formatter.py`: Formats Jenkins rows (`format_jenkins_rows`).
- `core/dispatcher.py`: Webex Markdown sender + bulk dispatch.
- `config/sources.yml`: Platform artifact definitions (used for collector setup).
- `config/channels.yml`: Webex rooms & people (enabled flags control sending).
- `scripts/send_jenkins_metrics.py`: Runner script (loads .env, sources.yml, channels.yml).

All legacy snapshot, CPU/Disk, cron components removed.

## Required Environment Variables
```
JENKINS_BASE_URL=https://jenkins.example.com
JENKINS_USER=your_user
JENKINS_API_TOKEN=your_api_token
JENKINS_JOB_PATH=job/coverity/job/master   # Example path segment
WEBEX_TOKEN=bot_access_token
```
Target (choose one):
```
WEBEX_ROOM_ID=XXXXXXXXXXXXXXX   # OR
WEBEX_PERSON_EMAIL=manager@example.com
```
Optional:
```
JENKINS_PLATFORM_MAP={"win32":"win32"}
JENKINS_ARTIFACT_ROOT=relative/root
```

## Run
```
python scripts/send_jenkins_metrics.py
```
Script loads `.env` (Jenkins + WEBEX_TOKEN), reads `sources.yml` for platforms, reads `channels.yml` for dispatch targets, then sends the Markdown table to all enabled entries.

## Output Example
```
# Jenkins Build Metrics
| Platform | Time (mm:ss) | Cache Hits | Total | Cache % | Errors |
|----------|--------------|-----------|-------|---------|--------|
| win32 | 05:42 | 1234 | 1500 | 0.8233 | |
| linux-x86 | 06:10 | 900 | 1200 | 0.7500 | missing bazel_cache |
```

Errors column lists issues per platform. Cache % = hits / total.

## Behavior Notes
- Uses `lastBuild` to always fetch the most recent build (regardless of success/failure).
- Duration from first + last timestamps in OutFile (mm:ss).
- Continues despite per-platform errors.

## Modify Platforms
Edit `config/sources.yml` platform entries (paths or names). Collector will use updated list automatically.
- Auth failures: Regenerate token; confirm user has Job/Read permission.
