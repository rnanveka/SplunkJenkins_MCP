"""Splunk Builds Collector - Daily build reports with intelligent failure analysis.

Workflow:
1. Query Splunk for latest builds (make + bazel status)
2. If both SUCCESS → report duration
3. If failure → check Swarm for delta changes (Makefile only)
4. If not delta → check Jenkins for greperror artifact
5. Classify as: Platform Failure (with error) or Intermittent Failure

Config: config/splunk_branches.yml
"""

import os
import time
import requests
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional
from collectors.base import Collector


class SplunkBuildsCollector(Collector):
    """Collector for Splunk FXOS/LINA build reports with intelligent failure analysis."""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.splunk_host = os.getenv("SPLUNK_HOST", "http://bgl-vms-vm1221:8089")
        self.splunk_token = os.getenv("SPLUNK_TOKEN")
        self.swarm_base = os.getenv("SWARM_BASE_URL", "")
        self.swarm_token = os.getenv("SWARM_API_TOKEN", "")
        self.jenkins_base = os.getenv("JENKINS_BASE_URL")
        self.jenkins_user = os.getenv("JENKINS_USER")
        self.jenkins_token = os.getenv("JENKINS_API_TOKEN")
        
        if not self.splunk_token:
            raise RuntimeError("SPLUNK_TOKEN not set in .env")
        
        # Load branch configs
        branch_file = Path(__file__).parent.parent / "config" / "splunk_branches.yml"
        if not branch_file.exists():
            raise RuntimeError(f"Branch config not found: {branch_file}")
        
        with open(branch_file) as f:
            data = yaml.safe_load(f)
            self.branches = [b for b in data.get("branches", []) if b.get("enabled", True)]
    
    def collect(self) -> Dict[str, Any]:
        """Collect build reports for all configured branches."""
        results = []
        
        for branch in self.branches:
            try:
                result = self._process_branch(branch)
                results.append(result)
            except Exception as e:
                results.append({
                    "branch": branch["name"],
                    "status": "❌ ERROR",
                    "error": str(e),
                    "make_status": None,
                    "bazel_status": None,
                    "review": None
                })
        
        return {
            "rows": results,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        }
    
    def _process_branch(self, branch_config: Dict[str, Any]) -> Dict[str, Any]:
        """Process a single branch: query Splunk, analyze failures."""
        branch_name = branch_config["name"]
        
        # Step 1: Query Splunk for latest build
        splunk_data = self._query_splunk(branch_config)
        
        if not splunk_data:
            return {
                "branch": branch_name,
                "status": "⚠️ NO DATA",
                "make_status": None,
                "bazel_status": None,
                "review": None,
                "avg_make_duration": None,
                "avg_bazel_duration": None,
                "error": "No builds found in last 24h"
            }
        
        review = splunk_data.get("Review", "")
        make_status = splunk_data.get("Last Make Precommit - Build Result", "UNKNOWN")
        bazel_status = splunk_data.get("Last Bazel Precommit - Build Result", "UNKNOWN")
        make_started = splunk_data.get("Last Make Precommit - Build Started at", "")
        bazel_started = splunk_data.get("Last Bazel Precommit - Build Started at", "")
        make_url = splunk_data.get("Last Make Precommit - Build URL", "")
        bazel_url = splunk_data.get("Last Bazel Precommit - Build URL", "")
        
        # Get average build durations
        avg_make_duration = splunk_data.get("avg_make_duration", None)
        avg_bazel_duration = splunk_data.get("avg_bazel_duration", None)
        
        # Construct Swarm review URL from review number
        review_url = f"https://sp4-fp-swarm.cisco.com/reviews/{review}" if review else ""
        
        # Base result dict with common fields
        base_result = {
            "branch": branch_name,
            "make_status": make_status,
            "bazel_status": bazel_status,
            "review": review,
            "review_url": review_url,
            "make_url": make_url,
            "bazel_url": bazel_url,
            "make_started": make_started,
            "bazel_started": bazel_started,
            "avg_make_duration": avg_make_duration,
            "avg_bazel_duration": avg_bazel_duration,
        }
        
        # Step 2: Both SUCCESS → collect duration
        if make_status == "SUCCESS" and bazel_status == "SUCCESS":
            return {
                **base_result,
                "status": "✅ SUCCESS",
                "error": None
            }
        
        # Step 3: Failure detected → check for delta change
        if review:
            is_delta = self._check_swarm_delta(review)
            if is_delta:
                return {
                    **base_result,
                    "status": "⚠️ DELTA CHANGE",
                    "error": "Makefile-only change (no .bazel/BUILD files)"
                }
        
        # Step 4: Check Jenkins for greperror
        failed_build_url = make_url if make_status != "SUCCESS" else bazel_url
        jenkins_error = self._check_jenkins_error(failed_build_url)
        
        if jenkins_error:
            return {
                **base_result,
                "status": "❌ PLATFORM FAILURE",
                "error": jenkins_error[:200]  # Truncate long errors
            }
        
        # Step 5: No greperror found → intermittent
        return {
            **base_result,
            "status": "⚠️ INTERMITTENT",
            "error": "Build failed but no platform errors found"
        }
    
    def _query_splunk(self, branch_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Query Splunk REST API for branch build data and average durations."""
        headers = {"Authorization": f"Bearer {self.splunk_token}"}
        
        # Construct SPL query based on dashboard filters
        project = branch_config.get("project", "boreas")
        branch_filter = branch_config.get("splunk_filter", "")
        
        # Query for latest build data
        spl_query = f"""
        search index=* project={project} {branch_filter} earliest=-24h
        | dedup Review
        | table Review "Review Owner" "Last Make Precommit - Build Started at" "Last Make Precommit - Build Result" "Last Make Precommit - Build URL" "Last Make Precommit - Build Duration" "Last Bazel Precommit - Build Started at" "Last Bazel Precommit - Build Result" "Last Bazel Precommit - Build URL" "Last Bazel Precommit - Build Duration"
        | head 1
        """
        
        try:
            # Create search job for latest build
            response = requests.post(
                f"{self.splunk_host}/services/search/jobs",
                headers=headers,
                data={"search": spl_query.strip(), "output_mode": "json"},
                verify=False,
                timeout=30
            )
            
            if response.status_code != 201:
                raise RuntimeError(f"Splunk query failed: {response.status_code} - {response.text}")
            
            search_id = response.json().get("sid")
            
            # Wait for completion (max 30 seconds)
            for _ in range(30):
                status_resp = requests.get(
                    f"{self.splunk_host}/services/search/jobs/{search_id}",
                    headers=headers,
                    params={"output_mode": "json"},
                    verify=False,
                    timeout=10
                )
                
                if status_resp.json()["entry"][0]["content"]["isDone"]:
                    break
                time.sleep(1)
            
            # Get results
            results_resp = requests.get(
                f"{self.splunk_host}/services/search/jobs/{search_id}/results",
                headers=headers,
                params={"output_mode": "json"},
                verify=False,
                timeout=10
            )
            
            results = results_resp.json().get("results", [])
            if not results:
                return None
            
            result = results[0]
            
            # Get average durations from the build duration fields
            # Duration fields are typically in format like "02:45:03.9691"
            result["avg_make_duration"] = result.get("Last Make Precommit - Build Duration", None)
            result["avg_bazel_duration"] = result.get("Last Bazel Precommit - Build Duration", None)
            
            return result
        
        except Exception as e:
            raise RuntimeError(f"Splunk query error: {str(e)}")
    
    def _check_swarm_delta(self, review: str) -> bool:
        """Check if review only has Makefile changes (delta change).
        
        Returns True if:
        - Only Makefile(s) changed
        - No .bazel or BUILD files changed
        """
        if not self.swarm_base or not self.swarm_token or not review:
            # Can't check without credentials, assume not delta
            return False
        
        try:
            # Query Swarm API for changed files
            headers = {"Authorization": f"Bearer {self.swarm_token}"}
            response = requests.get(
                f"{self.swarm_base}/api/v9/reviews/{review}/files",
                headers=headers,
                timeout=10
            )
            
            if response.status_code != 200:
                return False
            
            files = response.json().get("files", [])
            
            # Check if all files are Makefiles and none are .bazel or BUILD
            has_only_makefiles = True
            for file_path in files:
                filename = file_path.lower()
                if ".bazel" in filename or filename.endswith("build") or "/build" in filename:
                    return False  # Found bazel/BUILD file, not a delta change
                if "makefile" not in filename:
                    has_only_makefiles = False
            
            return has_only_makefiles
        
        except Exception:
            # On error, assume not delta (safer)
            return False
    
    def _check_jenkins_error(self, build_url: str) -> Optional[str]:
        """Check Jenkins for greperror artifact file using build URL from Splunk.
        
        Args:
            build_url: Full Jenkins build URL from Splunk (e.g., https://jenkins.../job/FXOS-Precommit/28079/)
            
        Returns error content if greperror file found, None otherwise.
        """
        if not build_url or not all([self.jenkins_user, self.jenkins_token]):
            return None
        
        try:
            auth = (self.jenkins_user, self.jenkins_token)
            
            # Get build artifacts from the specific build URL
            api_url = f"{build_url.rstrip('/')}/api/json"
            response = requests.get(api_url, auth=auth, timeout=10)
            
            if response.status_code != 200:
                return None
            
            artifacts = response.json().get("artifacts", [])
            
            # Find greperror file (case-insensitive search)
            for artifact in artifacts:
                filename = artifact.get("fileName", "").lower()
                rel_path = artifact.get("relativePath", "")
                
                # Look for patterns: greperror, grep_error, error.log, etc.
                if any(pattern in filename for pattern in ["grep", "error"]):
                    # Download error file
                    error_url = f"{build_url.rstrip('/')}/artifact/{rel_path}"
                    error_resp = requests.get(error_url, auth=auth, timeout=10)
                    
                    if error_resp.status_code == 200:
                        return error_resp.text.strip()
            
            return None
        
        except Exception:
            return None
