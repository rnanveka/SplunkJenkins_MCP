"""Splunk build reports formatter for Webex markdown."""

from typing import Dict, Any, List


def format_splunk_metrics(data: Dict[str, Any]) -> str:
    """
    Format Splunk build reports into rich Markdown table with durations and failures.
    
    Args:
        data: Collector result dict with 'rows' and 'timestamp' keys
        
    Returns:
        Markdown-formatted string with build status table and failure details
    """
    rows = data.get("rows", [])
    timestamp = data.get("timestamp", "Unknown")
    
    if not rows:
        return "# 📊 Daily Splunk Build Reports\n\n**No build data available for last 24 hours.**"
    
    # Calculate summary stats
    total = len(rows)
    success_count = sum(1 for r in rows if r.get("status") == "✅ SUCCESS")
    platform_failures = sum(1 for r in rows if "PLATFORM FAILURE" in r.get("status", ""))
    delta_changes = sum(1 for r in rows if "DELTA CHANGE" in r.get("status", ""))
    intermittent = sum(1 for r in rows if "INTERMITTENT" in r.get("status", ""))
    
    lines = [
        "# 📊 Daily Splunk Build Reports",
        f"**Generated:** {timestamp}",
        f"**Branches:** {total} | ✅ Success: {success_count} | ❌ Platform: {platform_failures} | ⚠️ Delta: {delta_changes} | ⚠️ Intermittent: {intermittent}",
        "",
        "| Branch | Make | Bazel | Avg Make Duration | Avg Bazel Duration | Status | Review |",
        "|:-------|:----:|:-----:|:-----------------:|:------------------:|:-------|:------:|"
    ]
    
    # Collect failures for detailed section
    failures: List[Dict[str, Any]] = []
    
    for r in rows:
        branch = r.get("branch", "-").upper()
        
        # Status icons for make/bazel with clickable links
        make_st = r.get("make_status", "")
        bazel_st = r.get("bazel_status", "")
        make_url = r.get("make_url", "")
        bazel_url = r.get("bazel_url", "")
        
        if make_url:
            make_icon = f"[✅]({make_url})" if make_st == "SUCCESS" else (f"[❌]({make_url})" if make_st == "FAILURE" else "—")
        else:
            make_icon = "✅" if make_st == "SUCCESS" else ("❌" if make_st == "FAILURE" else "—")
        
        if bazel_url:
            bazel_icon = f"[✅]({bazel_url})" if bazel_st == "SUCCESS" else (f"[❌]({bazel_url})" if bazel_st == "FAILURE" else "—")
        else:
            bazel_icon = "✅" if bazel_st == "SUCCESS" else ("❌" if bazel_st == "FAILURE" else "—")
        
        # Average durations
        avg_make = r.get("avg_make_duration") or "—"
        avg_bazel = r.get("avg_bazel_duration") or "—"
        
        # Overall status
        status = r.get("status", "-")
        
        # Review number with clickable link
        review = r.get("review", "-")
        review_url = r.get("review_url", "")
        if review and review != "-":
            if review_url:
                review_display = f"[CL#{review}]({review_url})"
            else:
                review_display = f"CL#{review}"
        else:
            review_display = "—"
        
        lines.append(f"| {branch} | {make_icon} | {bazel_icon} | {avg_make} | {avg_bazel} | {status} | {review_display} |")
        
        # Collect failures for detailed section
        if "SUCCESS" not in status:
            failures.append(r)
    
    # Add failure details section if there are any failures
    if failures:
        lines.extend([
            "",
            "---",
            "## ❌ Failure Details",
            ""
        ])
        
        for f in failures:
            branch = f.get("branch", "-").upper()
            status = f.get("status", "")
            make_st = f.get("make_status", "")
            bazel_st = f.get("bazel_status", "")
            review = f.get("review", "")
            review_url = f.get("review_url", "")
            error = f.get("error", "")
            
            # Build failure summary
            make_failed = make_st == "FAILURE"
            bazel_failed = bazel_st == "FAILURE"
            
            review_link = f"[CL#{review}]({review_url})" if review and review_url else (f"CL#{review}" if review else "")
            
            lines.append(f"### {branch}")
            
            if make_failed:
                make_url = f.get("make_url", "")
                if make_url:
                    lines.append(f"- **Make Failure**: [View Build]({make_url})")
                else:
                    lines.append(f"- **Make Failure**")
            
            if bazel_failed:
                bazel_url = f.get("bazel_url", "")
                if bazel_url:
                    lines.append(f"- **Bazel Failure**: [View Build]({bazel_url})")
                else:
                    lines.append(f"- **Bazel Failure**")
            
            if review_link:
                lines.append(f"- **Review**: {review_link}")
            
            if error:
                # Truncate long errors but show more detail than in table
                error_display = error[:300] + "..." if len(error) > 300 else error
                lines.append(f"- **Error**: `{error_display}`")
            
            lines.append("")
    
    # Footer with legend
    lines.extend([
        "---",
        "**Legend:**",
        "- ✅ SUCCESS: Both make and bazel builds passed",
        "- ⚠️ DELTA CHANGE: Only Makefile changed (no .bazel/BUILD files)",
        "- ❌ PLATFORM FAILURE: Build errors found in Jenkins artifacts",
        "- ⚠️ INTERMITTENT: Build failed but no platform errors detected",
    ])
    
    return "\n".join(lines)
