"""Jenkins build metrics formatter for Webex markdown."""

from typing import List, Dict, Any


# def format_jenkins_metrics(data: Dict[str, Any]) -> str:
#     """
#     Format Jenkins build metrics into clean Markdown for Webex.
    
#     Args:
#         data: Collector result dict with 'rows' key containing platform metrics
        
#     Returns:
#         Markdown-formatted string with build summary and platform details
#     """
#     rows = data.get('rows', [])
    
#     if not rows:
#         return "# Jenkins Build Metrics\n\n*No data available*"
    
#     # Build summary
#     total_platforms = len(rows)
#     platforms_with_errors = sum(1 for r in rows if r.get('errors'))
    
#     lines = [
#         "# 🔧 Jenkins Build Metrics",
#         f"**Total Platforms:** {total_platforms} | **Issues:** {platforms_with_errors}",
#         ""
#     ]
    
#     # Clean table with proper spacing
#     lines.extend([
#         "| Platform | Build Time | Cache Hit % | Hits / Total | Status |",
#         "|:---------|:----------:|:-----------:|:------------:|:-------|"
#     ])
    
#     for row in rows:
#         plat = row.get('platform', '-').upper()
#         dur = row.get('duration_mmss') or '—'
#         hit = row.get('cache_hit')
#         tot = row.get('cache_total')
#         pct = row.get('cache_pct')
#         errs = row.get('errors', [])
        
#         # Cache percentage display
#         if isinstance(pct, (int, float)):
#             pct_display = f"{pct:.1f}%"
#         else:
#             pct_display = "—"
        
#         # Cache ratio display
#         if hit is not None and tot is not None:
#             ratio = f"{hit:,} / {tot:,}"
#         else:
#             ratio = "—"
        
#         # Status icon
#         if errs:
#             status = f"⚠️ {errs[0][:30]}"  # First error, truncated
#         else:
#             status = "✅ OK"
        
#         lines.append(
#             f"| {plat:8} | {dur:^10} | {pct_display:^11} | {ratio:^12} | {status} |"
#         )
    
#     # Footer with timestamp
#     from datetime import datetime
#     timestamp = datetime.now().strftime("%Y-%m-%d %H:%M UTC")
#     lines.extend(["", f"*Generated: {timestamp}*"])
    
#     return '\n'.join(lines)


def format_jenkins_metrics_block(data: Dict[str, Any]) -> str:
    """
    Format Jenkins build metrics into a clean, fixed-width text block.
    Best for Webex / Slack where Markdown table alignment is unreliable.
    """

    rows = data.get("rows", [])
    job_type = data.get("job_type", "")
    build_number = data.get("build_number")
    job_path = data.get("job_path", "")
    
    if not rows:
        return "🔧 Jenkins Build Metrics\nNo data available"

    total_platforms = len(rows)
    issues = sum(1 for r in rows if r.get("errors"))

    # Fixed-width table header
    output = []
    
    # Title with job type if available
    if job_type:
        output.append(f"🔧 Jenkins Build Metrics - {job_type}")
    else:
        output.append("🔧 Jenkins Build Metrics")
    
    # Build info line
    if build_number:
        output.append(f"Build: #{build_number}")
    if job_path:
        output.append(f"Job: {job_path}")
    
    output.append(f"Total Platforms: {total_platforms:<3} |   Issues: {issues}")
    
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M UTC")
    output.append(f"Generated: {timestamp}\n")
    
    output.append("-" * 75)
    output.append(f"{'Platform':10} | {'Build Time':10} | {'Cache Hit %':10} | {'Hits / Total':16} | Status")
    output.append("-" * 75)

    for r in rows:
        plat = r.get("platform", "—").upper()
        dur = r.get("duration_mmss") or "—"
        pct = r.get("cache_pct")
        hit = r.get("cache_hit")
        tot = r.get("cache_total")
        errs = r.get("errors", [])

        pct_display = f"{pct:.1f}%" if isinstance(pct, (int, float)) else "—"
        ratio = f"{hit:,} / {tot:,}" if hit is not None and tot is not None else "—"
        status = "⚠️ duration parse failed" if errs else "✅ OK"

        # Row formatting with fixed-width padding
        output.append(
            f"{plat:10} | {dur:10} | {pct_display:10} | {ratio:16} | {status}"
        )

    output.append("-" * 75)

    return "```text\n" + "\n".join(output) + "\n```" 