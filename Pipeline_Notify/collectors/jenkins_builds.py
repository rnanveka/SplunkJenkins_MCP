"""Jenkins Builds collector: parses build durations and Bazel cache stats per platform.

Config (sources.yml -> collectors entry):
  - name: jenkins_builds
    enabled: true
    platforms:
      - id: arm
        dir: ARMsa/image
        outfile: ARM-OutFile.txt
        cache: bazel_cache.txt
      - id: armv
        dir: ARMVsa/image
        outfile: ARMV-OutFile.txt
        cache: bazel_cache.txt
      # ... add the rest: ssp, smp, arsenal, wpk, fp1k, fp3k, fp4k
    thresholds: {}

Env (.env):
  JENKINS_BASE_URL   e.g. https://jenkins.service.ntd.ciscolabs.com
  JENKINS_USER       your Jenkins username
  JENKINS_API_TOKEN  personal API token
  JENKINS_JOB_PATH   e.g. job/FXOS/job/FXOS_PRECOMMIT_BAZEL
  JENKINS_ARTIFACT_ROOT (optional) extra root prefix inside artifacts

This collector uses lastBuild (the most recent build regardless of result) and
fetches for each platform the OutFile and bazel_cache.
"""

from __future__ import annotations
import os
import re
import requests
from typing import Dict, Any, List, Optional, Tuple
from collectors.base import Collector

_BUILD_START = re.compile(r"BUILD_TIME_START\s*:\s*(.+)")
_BUILD_END = re.compile(r"BUILD_TIME_END\s*:\s*(.+)")


def _session(user: str, token: str) -> requests.Session:
    s = requests.Session()
    s.auth = (user, token)
    s.headers.update({"Accept": "application/json"})
    return s


def _choose_build_alias_and_number(session: requests.Session, base_url: str, job_path: str, specific_build: Optional[int] = None) -> Tuple[str, Optional[int]]:
    """Get the build to use.
    
    Args:
        session: Authenticated requests session
        base_url: Jenkins base URL
        job_path: Job path
        specific_build: If provided, use this specific build number instead of lastBuild
        
    Returns:
        Tuple of (build_alias_or_number, build_number)
    """
    if specific_build is not None:
        # Use specific build number directly
        return str(specific_build), specific_build
    
    # Get the latest build (regardless of success/failure status)
    api = f"{base_url.rstrip('/')}/{job_path.strip('/')}/api/json"
    r = session.get(api, timeout=15)
    if r.status_code != 200:
        return f"Job API {r.status_code}", None
    data = r.json()
    # Use lastBuild to get the most recent build regardless of result
    if data.get("lastBuild"):
        return "lastBuild", data["lastBuild"].get("number")
    return "No builds found", None


def _get_text(session: requests.Session, url: str) -> Tuple[Optional[str], Optional[str]]:
    try:
        r = session.get(url, timeout=20)
    except requests.RequestException as e:
        return None, str(e)
    if r.status_code == 200:
        return r.text, None
    return None, f"HTTP {r.status_code}"


def _parse_outfile_times(text: str) -> Tuple[Optional[str], Optional[str]]:
    s = _BUILD_START.search(text)
    e = _BUILD_END.search(text)
    start = s.group(1).strip() if s else None
    end = e.group(1).strip() if e else None
    return start, end


def _to_epoch_utc(raw: str) -> Optional[float]:
    if not raw:
        return None
    raw = raw.strip()
    # Example: Tue Nov 25 05:21:30 UTC 2025
    import datetime
    for fmt in ["%a %b %d %H:%M:%S %Z %Y", "%a %b %e %H:%M:%S %Z %Y"]:
        try:
            dt = datetime.datetime.strptime(raw, fmt)
            # Treat timezone as UTC
            return dt.replace(tzinfo=datetime.timezone.utc).timestamp()
        except Exception:
            continue
    return None


def _fmt_mm_ss(seconds: float) -> str:
    total = int(round(seconds))
    m = total // 60
    s = total % 60
    return f"{m:02d}:{s:02d}"


def _parse_asa_process_info(text: str) -> Tuple[Optional[int], Optional[int]]:
    """
    Parse ASA outfile to get cache hit and total processes from the second "Elapsed time" block.
    
    Looks for pattern like:
    INFO: Elapsed time: 880.623s, Critical Path: 29.94s
    INFO: 15030 processes: 14875 remote cache hit, 42 internal, 92 local, 21 processwrapper-sandbox.
    
    Returns:
        Tuple of (cache_hit, total_processes)
    """
    # Find all "Elapsed time" occurrences
    elapsed_pattern = re.compile(r"INFO:\s*Elapsed time:\s*([\d.]+)s", re.IGNORECASE)
    elapsed_matches = list(elapsed_pattern.finditer(text))
    
    if len(elapsed_matches) < 2:
        # Not enough elapsed time entries found
        return None, None
    
    # Get the second elapsed time match
    second_elapsed = elapsed_matches[1]
    
    # Look for the process info line after the second elapsed time
    # Pattern: INFO: 15030 processes: 14875 remote cache hit, ...
    remaining_text = text[second_elapsed.end():]
    
    # Match pattern like "INFO: 15030 processes: 14875 remote cache hit"
    process_pattern = re.compile(
        r"INFO:\s*(\d+)\s+processes:\s*(\d+)\s+remote cache hit",
        re.IGNORECASE
    )
    process_match = process_pattern.search(remaining_text)
    
    if process_match:
        total_processes = int(process_match.group(1))
        cache_hit = int(process_match.group(2))
        return cache_hit, total_processes
    
    return None, None


class JenkinsBuildsCollector(Collector):
    """Collect Jenkins build metrics per platform.

    Supports optional env override `JENKINS_PLATFORM_MAP` (JSON) to replace or
    augment platform definitions from sources.yml.
    """

    def collect(self) -> Dict[str, Any]:
        base_url = self.config.get("base_url") or os.getenv("JENKINS_BASE_URL")
        user = self.config.get("user") or os.getenv("JENKINS_USER")
        token = self.config.get("api_token") or os.getenv("JENKINS_API_TOKEN")
        job_path = self.config.get("job_path") or os.getenv("JENKINS_JOB_PATH")
        specific_build = self.config.get("build_number")  # Optional specific build number
        job_type = self.config.get("job_type", "")  # Optional job type for display
        
        if not all([base_url, user, token, job_path]):
            raise RuntimeError("Missing Jenkins env vars (BASE_URL/USER/API_TOKEN/JOB_PATH)")

        session = _session(user, token)
        alias, number = _choose_build_alias_and_number(session, base_url, job_path, specific_build)
        artifact_root = os.getenv("JENKINS_ARTIFACT_ROOT", "").strip("/ ")
        root_segment = f"{artifact_root}/" if artifact_root else ""

        rows: List[Dict[str, Any]] = []
        # Platforms come from config for easy editing
        platforms_cfg = self.config.get("platforms", [])
        # Allow env override with JSON mapping {"id": {"dir":..., "outfile":..., "cache":...}}
        try:
            import json as _json
            override = os.getenv("JENKINS_PLATFORM_MAP")
            if override:
                env_map = _json.loads(override)
                # Convert env_map into list form or update existing entries
                for pid, cfg in env_map.items():
                    # Replace if id matches, else append
                    replaced = False
                    for existing in platforms_cfg:
                        if existing.get('id') == pid:
                            existing.update(cfg)
                            replaced = True
                            break
                    if not replaced:
                        new_cfg = {'id': pid}
                        new_cfg.update(cfg)
                        platforms_cfg.append(new_cfg)
        except Exception:
            pass
        if not platforms_cfg:
            raise RuntimeError("No platforms configured for jenkins_builds collector")

        # Determine if this is ASA (different parsing logic)
        is_asa = job_type.upper() == 'ASA'

        for p in platforms_cfg:
            pid = p.get("id")
            dir_ = p.get("dir")
            outfile = p.get("outfile", "OutFile.txt")
            cache = p.get("cache")  # None for ASA
            if not (pid and dir_):
                rows.append({"platform": pid or "?", "errors": ["invalid config"]})
                continue

            base_art = f"{base_url.rstrip('/')}/{job_path.strip('/')}/{alias}/artifact/{root_segment}{dir_.strip('/') }"
            out_url = f"{base_art}/{outfile}"

            out_txt, oerr = _get_text(session, out_url)
            if out_txt is None and number is not None:
                num_base = f"{base_url.rstrip('/')}/{job_path.strip('/')}/{number}/artifact/{root_segment}{dir_.strip('/') }"
                out_txt, oerr2 = _get_text(session, f"{num_base}/{outfile}")
                if out_txt is None:
                    oerr = oerr or oerr2

            errors: List[str] = []
            duration_mmss: Optional[str] = None
            start_raw = None
            end_raw = None
            cache_hit = None
            cache_total = None
            cache_pct = None

            if is_asa:
                # ASA: Parse process info from outfile (no build time available)
                if out_txt:
                    cache_hit, cache_total = _parse_asa_process_info(out_txt)
                    
                    if cache_hit is not None and cache_total is not None and cache_total > 0:
                        cache_pct = round((cache_hit / cache_total) * 100.0, 2)
                    else:
                        errors.append("process info parse failed")
                else:
                    errors.append(f"OutFile not found: {oerr}")
            else:
                # FXOS: Parse BUILD_TIME_START/END and separate bazel_cache.txt
                cache_url = f"{base_art}/{cache}"
                
                cache_txt, cerr = _get_text(session, cache_url)
                if cache_txt is None and number is not None:
                    num_base = f"{base_url.rstrip('/')}/{job_path.strip('/')}/{number}/artifact/{root_segment}{dir_.strip('/') }"
                    cache_txt, cerr2 = _get_text(session, f"{num_base}/{cache}")
                    if cache_txt is None:
                        cerr = cerr or cerr2

                if out_txt:
                    start_raw, end_raw = _parse_outfile_times(out_txt)
                    se = _to_epoch_utc(start_raw) if start_raw else None
                    ee = _to_epoch_utc(end_raw) if end_raw else None
                    if se is not None and ee is not None and ee >= se:
                        duration_mmss = _fmt_mm_ss(ee - se)
                    else:
                        errors.append("duration parse failed")
                else:
                    errors.append(f"OutFile not found: {oerr}")

                if cache_txt:
                    nums = re.findall(r"[-+]?[0-9]*\.?[0-9]+", cache_txt)
                    try:
                        if len(nums) >= 2:
                            cache_hit = int(float(nums[0]))
                            cache_total = int(float(nums[1]))
                            if len(nums) >= 3:
                                cache_pct = float(nums[2])
                            elif cache_total and cache_hit is not None:
                                cache_pct = round((cache_hit / cache_total) * 100.0, 4)
                        else:
                            errors.append("cache parse failed")
                    except Exception:
                        errors.append("cache parse failed")
                else:
                    errors.append(f"bazel_cache not found: {cerr}")

            rows.append({
                "platform": pid,
                "duration_mmss": duration_mmss,
                "start": start_raw,
                "end": end_raw,
                "cache_hit": cache_hit,
                "cache_total": cache_total,
                "cache_pct": cache_pct,
                "errors": errors,
            })

        # Provide a generic 'percent' for snapshot severity (unused here)
        return {
            "percent": 0,
            "rows": rows,
            "job_type": job_type,
            "build_number": number,
            "job_path": job_path,
        }
