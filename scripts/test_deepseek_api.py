#!/usr/bin/env python3
"""Test the DeepSeek API: (1) text completion on deepseek-flash, (2) native vision
(image input). Prints results and NEVER prints the API key.

Usage:  source the key (e.g. runtime/.env or ~/.tradinglab_secrets.env), then
        python3 scripts/test_deepseek_api.py
"""
import base64, json, os, sys, urllib.error, urllib.request

ENDPOINT = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
# 1x1 transparent PNG (trivial image; only probes whether the endpoint accepts images)
TINY_PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
)


def call(messages, max_tokens=16, timeout=90, json_mode=False):
    payload = {'model': MODEL, 'thinking': {'type': 'disabled'},
               'max_tokens': max_tokens, 'messages': messages}
    if json_mode:
        payload['response_format'] = {'type': 'json_object'}
    req = urllib.request.Request(ENDPOINT, data=json.dumps(payload).encode(), method='POST',
                                 headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'],
                                          'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        print(json.dumps({'error': 'DEEPSEEK_API_KEY not set in this environment'}))
        return 2
    out = {'model': MODEL, 'endpoint': ENDPOINT, 'key_set': bool(key)}

    # 1. text completion (json mode needs the word 'json' in the prompt)
    try:
        r = call([{'role': 'user', 'content': 'Return a JSON object with ok true.'}], json_mode=True)
        out['text_completion'] = {'ok': True,
                                  'finish_reason': r['choices'][0].get('finish_reason'),
                                  'reply': r['choices'][0]['message']['content'][:120],
                                  'usage': r.get('usage', {}).get('total_tokens')}
    except urllib.error.HTTPError as e:
        out['text_completion'] = {'ok': False, 'http': e.code, 'detail': e.read().decode()[:300]}
    except Exception as e:
        out['text_completion'] = {'ok': False, 'error': type(e).__name__ + ': ' + str(e)[:200]}

    # 2. native vision (image input; no json_mode so it doesn't mask the real error)
    try:
        img_b64 = base64.b64encode(TINY_PNG).decode()
        r = call([{'role': 'user', 'content': [
            {'type': 'text', 'text': 'Describe this image in one word.'},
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
