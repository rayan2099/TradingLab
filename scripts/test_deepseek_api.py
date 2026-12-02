#!/usr/bin/env python3
"""Test the DeepSeek API: (1) text completion on deepseek-flash, (2) native vision
(image input). Prints results and NEVER prints the API key.

Usage:  DEEPSEEK_API_KEY=... python3 scripts/test_deepseek_api.py
        (or run inside a shell that sourced runtime/.env)
"""
import base64, json, os, sys, urllib.error, urllib.request

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
# 1x1 transparent PNG (a trivial image; only tests whether the endpoint accepts images)
TINY_PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
)


def call(messages, max_tokens=16, timeout=60):
    body = json.dumps({'model': MODEL, 'thinking': {'type': 'disabled'},
                       'max_tokens': max_tokens,
                       'response_format': {'type': 'json_object'},
                       'messages': messages}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST', headers={
        'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
        'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        print(json.dumps({'error': 'DEEPSEEK_API_KEY not set in this environment'}))
        return 2
    out = {'model': MODEL, 'endpoint': ENDPOINT, 'key_set': bool(key)}

    # 1. text completion
    try:
        r = call([{'role': 'user', 'content': '{"q":"reply with exactly {\"ok\":true}"}'}])
        out['text_completion'] = {'ok': True,
                                  'finish_reason': r['choices'][0].get('finish_reason'),
                                  'usage': r.get('usage', {}).get('total_tokens')}
    except urllib.error.HTTPError as e:
        out['text_completion'] = {'ok': False, 'http': e.code, 'detail': e.read().decode()[:300]}
    except Exception as e:
        out['text_completion'] = {'ok': False, 'error': type(e).__name__ + ': ' + str(e)[:200]}

    # 2. native vision (image input)
    try:
        img_b64 = base64.b64encode(TINY_PNG).decode()
        r = call([{'role': 'user', 'content': [
            {'type': 'text', 'text': 'describe this image in one word'},
            {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + img_b64}},
        ]}])
        out['vision'] = {'supported': True,
                         'reply': r['choices'][0]['message']['content'][:120]}
    except urllib.error.HTTPError as e:
        out['vision'] = {'supported': False, 'http': e.code, 'detail': e.read().decode()[:300]}
    except Exception as e:
        out['vision'] = {'supported': False, 'error': type(e).__name__ + ': ' + str(e)[:200]}

    print(json.dumps(out, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
