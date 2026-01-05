import os
import sys
from pathlib import Path
from typing import Any, Dict, Any as AnyType, Optional

# Ensure project root (parent directory) is on sys.path so sibling packages are importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import yaml
from dotenv import load_dotenv, find_dotenv
from collectors.jenkins_builds import JenkinsBuildsCollector
from core.dispatcher import create_dispatcher
from core.formatters import get_formatter


# Mapping of job aliases to their env variable names
JOB_PATH_MAP = {
    'FXOS_PB': 'JENKINS_JOB_PATH_FXOS_PB',
    'ASA': 'JENKINS_JOB_PATH_ASA',
}


def _env(name: str, required: bool = True, default: Any = None):
    val = os.getenv(name, default)
    if required and not val:
        print(f"Missing required env var: {name}", file=sys.stderr)
        sys.exit(2)
    return val


def _load_yaml(path: Path) -> Dict[str, AnyType]:
    if not path.exists():
        print(f"Missing configuration file: {path}", file=sys.stderr)
        sys.exit(2)
    with open(path, 'r') as f:
        return yaml.safe_load(f) or {}


def _print_usage():
    print("Usage: python send_jenkins_metrics.py <JOB_TYPE> [BUILD_NUMBER]", file=sys.stderr)
    print("  JOB_TYPE: FXOS_PB or ASA", file=sys.stderr)
    print("  BUILD_NUMBER: (optional) specific build number, defaults to lastBuild", file=sys.stderr)
    print("\nExamples:", file=sys.stderr)
    print("  python send_jenkins_metrics.py FXOS_PB        # Get last build of FXOS precommit bazel", file=sys.stderr)
    print("  python send_jenkins_metrics.py FXOS_PB 11068  # Get specific build 11068", file=sys.stderr)
    print("  python send_jenkins_metrics.py ASA            # Get last build of ASA precommit bazel", file=sys.stderr)
    sys.exit(1)


def _parse_args() -> tuple[str, Optional[int]]:
    """Parse command line arguments.
    
    Returns:
        tuple: (job_type, build_number or None for lastBuild)
    """
    if len(sys.argv) < 2:
        _print_usage()
    
    job_type = sys.argv[1].upper()
    if job_type not in JOB_PATH_MAP:
        print(f"Error: Unknown job type '{sys.argv[1]}'. Must be one of: {', '.join(JOB_PATH_MAP.keys())}", file=sys.stderr)
        _print_usage()
    
    build_number: Optional[int] = None
    if len(sys.argv) >= 3:
        try:
            build_number = int(sys.argv[2])
        except ValueError:
            print(f"Error: BUILD_NUMBER must be an integer, got '{sys.argv[2]}'", file=sys.stderr)
            _print_usage()
    
    return job_type, build_number


def main():
    # Parse command line arguments first
    job_type, build_number = _parse_args()
    
    # Load .env automatically if present (does not override existing env)
    env_path = find_dotenv()
    if env_path:
        load_dotenv(env_path, override=False)

    jenkins_base = _env('JENKINS_BASE_URL')
    jenkins_user = _env('JENKINS_USER')
    jenkins_token = _env('JENKINS_API_TOKEN')
    
    # Get job path based on job type argument
    job_path_env_var = JOB_PATH_MAP[job_type]
    job_path = _env(job_path_env_var)
    
    print(f"Job Type: {job_type}")
    print(f"Job Path: {job_path}")
    if build_number:
        print(f"Build Number: {build_number}")
    else:
        print("Build Number: lastBuild (latest)")

    project_root = Path(__file__).parent.parent
    config_dir = project_root / 'config'
    sources_cfg = _load_yaml(config_dir / 'sources.yml')
    channels_cfg = _load_yaml(config_dir / 'channels.yml')

    # Extract platforms from sources.yml jenkins_builds entry based on job type
    platforms = []
    for c in sources_cfg.get('collectors', []):
        if c.get('name') == 'jenkins_builds':
            # Select platform config based on job type
            if job_type == 'ASA':
                platforms = c.get('platforms_asa', [])
            else:  # FXOS_PB
                platforms = c.get('platforms_fxos_pb', [])
            break
    if not platforms:
        print(f'No platforms defined for jenkins_builds ({job_type}) in sources.yml', file=sys.stderr)
        sys.exit(2)

    collector = JenkinsBuildsCollector({
        'base_url': jenkins_base.rstrip('/'),
        'user': jenkins_user,
        'api_token': jenkins_token,
        'job_path': job_path.strip('/'),
        'platforms': platforms,
        'build_number': build_number,  # Pass specific build number (or None for lastBuild)
        'job_type': job_type,  # Pass job type for display and parsing logic
    })

    result = collector.collect()
    
    # Dynamically select formatter based on collector type
    collector_type = 'jenkins_builds'  # Could be extracted from sources_cfg if multiple collectors supported
    formatter = get_formatter(collector_type)
    md = formatter(result)

    token = _env('WEBEX_TOKEN')

    dispatcher = create_dispatcher()
    results = dispatcher.dispatch(md, channels_cfg)
    total_sent = results['rooms_sent'] + results['people_sent']
    if total_sent == 0:
        print('No messages dispatched (check channels.yml enabled flags).', file=sys.stderr)
        sys.exit(3)
    print(f"Metrics sent: rooms {results['rooms_sent']} (fail {results['rooms_failed']}), people {results['people_sent']} (fail {results['people_failed']})")


if __name__ == '__main__':
    main()
