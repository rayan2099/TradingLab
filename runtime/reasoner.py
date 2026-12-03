"""Provider adapters for the Universal Model Examination System.

Each adapter maps the common `reason(provider, model, messages)` interface to the vendor API.
DeepSeek is live; OpenAI/Anthropic/Gemini are implemented and require their keys (documented, not
purchased). No provider owns the knowledge/retrieval/scoring layers.
"""
import json, os, time, urllib.error, urllib.request


def _post(url, headers, body, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST', headers=headers)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{e.code} {e.read().decode()[:200]}')
    return raw, (time.time() - t0) * 1000


def reason(provider, model, messages):
    if provider == 'deepseek':
        key = os.environ['DEEPSEEK_API_KEY']
        body = {'model': model, 'thinking': {'type': 'disabled'}, 'max_tokens': 350,
                'response_format': {'type': 'json_object'}, 'messages': messages}
        raw, ms = _post('https://api.deepseek.com/chat/completions',
                        {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}, body)
        return {'content': raw['choices'][0]['message']['content'], 'usage': raw.get('usage', {}),
                'latency_ms': ms}
    if provider == 'openai':
        key = os.environ['OPENAI_API_KEY']
        body = {'model': model, 'max_tokens': 350, 'response_format': {'type': 'json_object'}, 'messages': messages}
        raw, ms = _post('https://api.openai.com/v1/chat/completions',
                        {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}, body)
        return {'content': raw['choices'][0]['message']['content'], 'usage': raw.get('usage', {}),
                'latency_ms': ms}
    if provider == 'anthropic':
        key = os.environ['ANTHROPIC_API_KEY']
        body = {'model': model, 'max_tokens': 350,
                'system': 'Return valid JSON only.', 'messages': messages}
        raw, ms = _post('https://api.anthropic.com/v1/messages',
                        {'x-api-key': key, 'anthropic-version': '2023-06-01', 'Content-Type': 'application/json'}, body)
        return {'content': raw['content'][0]['text'], 'usage': raw.get('usage', {}), 'latency_ms': ms}
    if provider == 'gemini':
        key = os.environ['GEMINI_API_KEY']
        contents = [{'role': 'user' if m['role'] == 'user' else 'model', 'parts': [{'text': m['content']}]}
                    for m in messages]
        body = {'contents': contents, 'generationConfig': {'maxOutputTokens': 350}}
        raw, ms = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}',
                        {'Content-Type': 'application/json'}, body)
        return {'content': raw['candidates'][0]['content']['parts'][0]['text'], 'usage': {}, 'latency_ms': ms}
    raise ValueError(f'unknown provider {provider}')
