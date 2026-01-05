# MCP Integration Plan - Jenkins & Splunk

## Goal

Build an MCP (Model Context Protocol) server that exposes our Jenkins and Splunk collectors as AI-callable tools. This allows AI assistants to fetch build metrics, analyze failures, and send reports on demand.

---

## What Problem Are We Solving?

**Current Pain Points:**
- Manual script execution for every report
- Need to remember command syntax (`python send_jenkins_metrics.py FXOS_PB 11068`)
- Can't quickly ask "what's the build status?" without running scripts
- No conversational interface to query build data

**After MCP:**
- Ask AI: "Get Jenkins metrics for FXOS build 11068"
- Ask AI: "Is cairo branch passing?"
- Ask AI: "Show me all failed branches today"
- Ask AI: "Send Splunk report to my Webex"

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        AI Assistant                              │
│                   (Copilot / Claude / etc)                       │
└─────────────────────────────┬───────────────────────────────────┘
                              │ MCP Protocol (JSON-RPC)
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Webex Infra MCP Server (Orchestrator)               │
│                                                                  │
│  ┌──────────────────┐  ┌──────────────────┐  ┌────────────────┐ │
│  │ get_build_       │  │ get_branch_      │  │ send_report    │ │
│  │ metrics          │  │ status           │  │                │ │
│  └────────┬─────────┘  └────────┬─────────┘  └───────┬────────┘ │
│           │                     │                    │          │
│  ┌────────▼─────────────────────▼────────────────────▼─────────┐│
│  │                    MCP Client Layer                          ││
│  │           (Calls external MCP servers as tools)              ││
│  └──────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
                              │
           ┌──────────────────┼──────────────────┐
           │                  │                  │
           ▼                  ▼                  ▼
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│   Jenkins MCP    │ │   Splunk MCP     │ │   Webex MCP      │
│   Server         │ │   Server         │ │   Server         │
│                  │ │                  │ │   (optional)     │
│ ┌──────────────┐ │ │ ┌──────────────┐ │ │ ┌──────────────┐ │
│ │get_build     │ │ │ │search        │ │ │ │send_message  │ │
│ │get_job_info  │ │ │ │get_report    │ │ │ │create_room   │ │
│ │list_builds   │ │ │ │list_alerts   │ │ │ │              │ │
│ └──────────────┘ │ │ └──────────────┘ │ │ └──────────────┘ │
└────────┬─────────┘ └────────┬─────────┘ └────────┬─────────┘
         │                    │                    │
         ▼                    ▼                    ▼
   ┌──────────┐         ┌──────────┐         ┌──────────┐
   │ Jenkins  │         │ Splunk   │         │ Webex    │
   │ API      │         │ API      │         │ API      │
   └──────────┘         └──────────┘         └──────────┘
```

**Key Difference:** Your MCP server becomes an **orchestrator** that calls other specialized MCP servers (Jenkins MCP, Splunk MCP) rather than directly hitting APIs. This enables:
- Reuse of existing community MCP servers
- Separation of concerns
- Each MCP server can be maintained independently
- Mix and match different MCP servers as needed

---

## MCP Tools to Build

### Phase 1: Read-Only Tools (Query Data)

| Tool Name | Description | Parameters | Returns |
|-----------|-------------|------------|---------|
| `get_jenkins_metrics` | Get build metrics for a job | `job_type` (FXOS_PB/ASA), `build_number` (optional) | Formatted build table |
| `get_splunk_report` | Get daily build report for all branches | None | Full report with failures |
| `get_branch_status` | Get status of a specific branch | `branch` (fxos_19/fxos_18/cairo) | Branch status summary |
| `list_failed_branches` | List all currently failing branches | None | List of failures with errors |

### Phase 2: Action Tools (Do Something)

| Tool Name | Description | Parameters | Returns |
|-----------|-------------|------------|---------|
| `send_jenkins_report` | Collect & send Jenkins report to Webex | `job_type`, `build_number`, `target` (room/email) | Success/failure message |
| `send_splunk_report` | Collect & send Splunk report to Webex | `target` (optional, uses channels.yml) | Success/failure message |

### Phase 3: Analysis Tools (Smart Queries)

| Tool Name | Description | Parameters | Returns |
|-----------|-------------|------------|---------|
| `compare_builds` | Compare two Jenkins builds | `job_type`, `build1`, `build2` | Diff of metrics |
| `get_failure_trend` | Show failure trend over time | `branch`, `days` | Trend summary |
| `analyze_cache_regression` | Detect cache hit regressions | `job_type`, `threshold` | Platforms with drops |

---

## File Structure After Implementation

```
webex_infra/
├── collectors/                 # Existing - REUSED
│   ├── base.py
│   ├── jenkins_builds.py
│   └── splunk_builds.py
├── core/                       # Existing - REUSED
│   ├── dispatcher.py
│   └── formatters/
├── config/                     # Existing - REUSED
│   ├── channels.yml
│   ├── sources.yml
│   └── splunk_branches.yml
├── scripts/                    # Existing - Still works standalone
│   ├── send_jenkins_metrics.py
│   └── send_splunk_reports.py
├── mcp/                        # NEW - MCP Server
│   ├── __init__.py
│   ├── server.py               # Main MCP server
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── jenkins_tools.py    # Jenkins MCP tools
│   │   ├── splunk_tools.py     # Splunk MCP tools
│   │   └── webex_tools.py      # Webex dispatch tools
│   └── config.py               # MCP-specific config
├── mcp_server.py               # Entry point to run MCP server
└── planmcp.md                  # This file
```

---

## Implementation Plan

### Step 1: Setup MCP Framework
- [ ] Install `mcp` Python SDK
- [ ] Create basic MCP server that starts and responds
- [ ] Test with simple "ping" tool

### Step 2: Integrate Jenkins Tools
- [ ] Create `get_jenkins_metrics` tool
- [ ] Wire it to existing `JenkinsBuildsCollector`
- [ ] Format output using existing formatter
- [ ] Test: "Get FXOS build metrics"

### Step 3: Integrate Splunk Tools
- [ ] Create `get_splunk_report` tool
- [ ] Create `get_branch_status` tool
- [ ] Create `list_failed_branches` tool
- [ ] Wire to existing `SplunkBuildsCollector`
- [ ] Test: "Show me failed branches"

### Step 4: Add Webex Action Tools
- [ ] Create `send_jenkins_report` tool
- [ ] Create `send_splunk_report` tool
- [ ] Wire to existing `WebexDispatcher`
- [ ] Test: "Send Splunk report to my email"

### Step 5: Testing & Polish
- [ ] Test all tools end-to-end
- [ ] Add error handling for API failures
- [ ] Add input validation
- [ ] Write usage documentation

### Step 6: Configure for VS Code
- [ ] Create MCP config file
- [ ] Register with Copilot/Claude
- [ ] Test in VS Code chat

---

## How MCP Works (Quick Reference)

**MCP Protocol:**
- Uses JSON-RPC 2.0 over stdio
- Server declares available tools
- Client (AI) calls tools with parameters
- Server returns results

**Tool Definition Example:**
```python
@server.tool()
async def get_jenkins_metrics(
    job_type: str,        # Required: "FXOS_PB" or "ASA"
    build_number: int = None  # Optional: specific build
) -> str:
    """
    Get Jenkins build metrics for a job.
    
    Returns formatted table with platform, build time, cache stats.
    """
    # ... implementation
```

**How AI Calls It:**
```
User: "Get Jenkins metrics for FXOS build 11068"

AI thinks: I should use get_jenkins_metrics tool
AI calls: get_jenkins_metrics(job_type="FXOS_PB", build_number=11068)
AI receives: formatted metrics table
AI responds: "Here are the metrics for build 11068: ..."
```

---

## Environment Setup

**Required Environment Variables (.env):**
```
# Existing (already have these)
JENKINS_BASE_URL=...
JENKINS_USER=...
JENKINS_API_TOKEN=...
JENKINS_JOB_PATH_FXOS_PB=...
JENKINS_JOB_PATH_ASA=...
SPLUNK_HOST=...
SPLUNK_TOKEN=...
SWARM_BASE_URL=...
SWARM_API_TOKEN=...
WEBEX_TOKEN=...

# New for MCP (if needed)
MCP_SERVER_PORT=8080  # Optional, for HTTP mode
```

**Dependencies to Add (requirements.txt):**
```
mcp>=1.0.0
```

---

## Success Criteria

**Phase 1 Done When:**
- [ ] Can ask AI "Get Jenkins metrics for FXOS" and get formatted response
- [ ] Can ask AI "What branches are failing?" and get list
- [ ] Can ask AI "Show Cairo build status" and get details

**Phase 2 Done When:**
- [ ] Can ask AI "Send Jenkins report to my Webex" and it actually sends
- [ ] Can ask AI "Send Splunk report" and it dispatches to configured channels

**Fully Done When:**
- [ ] All tools work reliably
- [ ] Error messages are helpful
- [ ] Documentation is complete
- [ ] Team can use it in their VS Code

---

## Example Conversations (Target UX)

**Scenario 1: Quick Status Check**
```
User: Is FXOS_19 build passing?
AI: ✅ FXOS_19 is passing
    - Make: SUCCESS
    - Bazel: SUCCESS  
    - Avg Make Duration: 02:45:03
    - Avg Bazel Duration: 02:10:20
```

**Scenario 2: Investigate Failure**
```
User: What's wrong with Cairo?
AI: ❌ CAIRO has failures:
    - Make: FAILURE (5 UT failed)
    - Bazel: FAILURE
    - Error: /workspace/Xpix/target/unittest_x86_64/BUILD.bazel:76:8...
    - Review: CL#9012
```

**Scenario 3: Send Report**
```
User: Send today's Splunk report to my Webex
AI: ✅ Splunk report sent to rnanveka@cisco.com
    - 3 branches reported
    - 1 success, 2 failures
```

**Scenario 4: Compare Builds**
```
User: Compare FXOS build 11068 vs 11067
AI: Build Comparison:
    | Metric     | #11067  | #11068  | Change |
    |------------|---------|---------|--------|
    | ARM Time   | 12:45   | 12:34   | -11s   |
    | Cache Hit  | 97.2%   | 98.5%   | +1.3%  |
```

---

## Questions to Decide

1. **Stdio vs HTTP?**
   - Stdio: Simpler, works with VS Code MCP
   - HTTP: Can be called from anywhere, more complex

2. **Authentication?**
   - Rely on existing .env tokens
   - Or add MCP-level auth?

3. **Caching?**
   - Cache Splunk/Jenkins responses for X minutes?
   - Or always fetch fresh?

4. **Error Handling?**
   - Return errors as text to AI?
   - Or raise exceptions?

---

## Next Steps

1. **Create basic MCP server** - Get hello world working
2. **Add first tool** - `get_jenkins_metrics`
3. **Test with VS Code** - Make sure AI can call it
4. **Iterate** - Add more tools one by one

---

## Resources

- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [MCP Specification](https://spec.modelcontextprotocol.io/)
- [VS Code MCP Integration](https://code.visualstudio.com/docs/copilot/chat/mcp-servers)
