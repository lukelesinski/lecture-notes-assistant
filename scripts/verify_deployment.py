"""Verify live configuration and the exact commit after a CI deployment. No Azure keys required."""

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request


def read_json(url, timeout=10):
    request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def check_release(base_url, revision, fetch=read_json):
    nonce = urllib.parse.urlencode({'revision': revision, 'check': time.time_ns()})
    health = fetch(f'{base_url.rstrip("/")}/health?{nonce}')
    if health.get('status') != 'ok' or not health.get('ffmpeg_available'):
        raise ValueError('App health or audio conversion is not ready')
    settings = health.get('configuration_present', {})
    required = ('AZURE_SPEECH_KEY', 'AZURE_SPEECH_REGION', 'AZURE_LANGUAGE_KEY',
                'AZURE_LANGUAGE_ENDPOINT', 'APPLICATIONINSIGHTS_CONNECTION_STRING')
    if not all(settings.get(name) for name in required) or not health.get('azure_export_enabled'):
        raise ValueError('Required runtime configuration or Azure telemetry is missing')
    release = fetch(f'{base_url.rstrip("/")}/static/release.json?{nonce}')
    if release.get('revision') != revision:
        raise ValueError('The live app is not serving the expected commit yet')
    return health, release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--attempts', type=int, default=30)
    parser.add_argument('--interval', type=float, default=10)
    args = parser.parse_args()
    if not args.url.startswith('https://'):
        parser.error('--url must use HTTPS')
    if args.attempts < 1 or args.interval < 0:
        parser.error('Use positive attempts and a nonnegative interval')
    for attempt in range(1, args.attempts + 1):
        try:
            check_release(args.url, args.revision)
            print(f'Live health and deployed commit verified: {args.revision}')
            print('Run one recording on the live URL to confirm the complete Azure pipeline.')
            return
        except (urllib.error.URLError, OSError, ValueError, TypeError, AttributeError) as error:
            # Never print a response body, which could contain unexpected service details.
            reason = str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError) else type(error).__name__
            print(f'Waiting for deployment ({attempt}/{args.attempts}): {reason}', flush=True)
            if attempt < args.attempts:
                time.sleep(args.interval)
    raise SystemExit('Live deployment verification failed; inspect App Service logs and this workflow run.')


if __name__ == '__main__':
    main()
