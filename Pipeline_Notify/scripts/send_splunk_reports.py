import os
import sys
from pathlib import Path
from typing import Any, Dict

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import yaml
from dotenv import load_dotenv, find_dotenv
from collectors.splunk_builds import SplunkBuildsCollector
from core.dispatcher import create_dispatcher
from core.formatters import get_formatter


def _env(name: str, required: bool = True, default: Any = None):
    val = os.getenv(name, default)
    if required and not val:
        print(f"Missing required env var: {name}", file=sys.stderr)
        sys.exit(2)
    return val


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        print(f"Missing configuration file: {path}", file=sys.stderr)
        sys.exit(2)
    with open(path, 'r') as f:
        return yaml.safe_load(f) or {}


def main():
    # Load .env automatically if present
    env_path = find_dotenv()
    if env_path:
        load_dotenv(env_path, override=False)

    # Validate required env vars
    splunk_host = _env('SPLUNK_HOST', required=False, default='http://bgl-vms-vm1221:8089')
    splunk_token = _env('SPLUNK_TOKEN')
    webex_token = _env('WEBEX_TOKEN')

    project_root = Path(__file__).parent.parent
    config_dir = project_root / 'config'
    
    # Load configs
    branches_cfg = _load_yaml(config_dir / 'splunk_branches.yml')
    channels_cfg = _load_yaml(config_dir / 'channels.yml')

    # Create collector with minimal config (branches loaded internally)
    collector = SplunkBuildsCollector({
        'name': 'splunk',
        'enabled': True
    })

    print("Collecting Splunk build reports...")
    result = collector.collect()
    
    # Format using registry
    formatter = get_formatter('splunk')
    md = formatter(result)

    # Dispatch to Webex
    print("Sending to Webex...")
    dispatcher = create_dispatcher()
    results = dispatcher.dispatch(md, channels_cfg)
    
    total_sent = results['rooms_sent'] + results['people_sent']
    if total_sent == 0:
        print('No messages dispatched (check channels.yml enabled flags).', file=sys.stderr)
        sys.exit(3)
    
    print(f"✅ Splunk reports sent: rooms {results['rooms_sent']} (fail {results['rooms_failed']}), people {results['people_sent']} (fail {results['people_failed']})")


if __name__ == '__main__':
    main()
