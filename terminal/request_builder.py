"""Deterministic OpenAI request construction with an explicit stable cache prefix."""
import hashlib,json

def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def stable_prefix(system,rules,schema):
    text=canonical({'instructions':system,'methodology_rules':rules,'ptdp_schema':schema})
    return {'role':'developer','content':[{'type':'input_text','text':text,
        'prompt_cache_breakpoint':{'mode':'explicit','ttl':'12h'}}]}

def build_request(model,effort,max_output_tokens,system,rules,schema,dynamic):
    prefix=stable_prefix(system,rules,schema)
    body={'model':model,'input':[prefix,{'role':'user','content':[{'type':'input_text','text':canonical(dynamic)}]}],
          'prompt_cache_options':{'mode':'explicit','ttl':'30m'},
          'text':{'format':{'type':'json_object'}},'reasoning':{'effort':effort},
          'max_output_tokens':max_output_tokens,'store':False}
    raw=canonical(body).encode()
    return raw,hashlib.sha256(canonical(prefix).encode()).hexdigest()

