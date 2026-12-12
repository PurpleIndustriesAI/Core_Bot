"""Owner initiated local inference trial. No tools, cloud fallback or automatic send."""
from __future__ import annotations
import http.client
import json
import re
import time
from pathlib import Path
from .transports import strict_json, credential

MAX_REPLY = 2 * 1024 * 1024
MAX_CONTEXT = 24000  # characters, not a measured token window
MAX_REQUEST_BYTES = 160_000
MAX_FILE = 12000

class TrialError(RuntimeError):
    pass

class LocalHTTPError(TrialError):
    def __init__(self,status):
        self.status=status
        super().__init__(f'Local endpoint HTTP {status}; no retry or fallback')

class LocalModel:
    def __init__(self, port, token=None, timeout=120, guard=None):
        if type(port) is not int or not 1024 <= port <= 65535:
            raise TrialError('Invalid local port')
        if type(timeout) is not int or not 1 <= timeout <= 180:
            raise TrialError('Invalid timeout')
        self.port, self.timeout = port, timeout
        self.guard = guard or (lambda: None)
        self.token = credential(token) if token is not None else None

    def _request(self, path, payload=None):
        if path not in ('/v1/models', '/v1/chat/completions'):
            raise TrialError('Unsupported route')
        self.guard()
        raw = None if payload is None else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        if raw is not None and len(raw) > MAX_REQUEST_BYTES:
            raise TrialError('Request too large')
        headers = {'Accept':'application/json','Content-Type':'application/json'}
        if self.token is not None:
            headers['Authorization'] = 'Bearer ' + self.token
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=self.timeout)
        deadline = time.monotonic() + self.timeout
        try:
            conn.request('GET' if raw is None else 'POST', path, body=raw, headers=headers)
            res = conn.getresponse()
            if res.status != 200:
                raise LocalHTTPError(res.status)
            if res.getheader('Content-Type','').split(';')[0].strip().lower() != 'application/json':
                raise TrialError('Local endpoint did not return JSON')
            data = bytearray()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TrialError('Local response deadline exceeded')
                if conn.sock is not None:
                    conn.sock.settimeout(remaining)
                chunk = res.read1(min(65536, MAX_REPLY + 1 - len(data)))
                data.extend(chunk)
                if len(data) > MAX_REPLY:
                    raise TrialError('Local reply too large')
                if not chunk:
                    break
            self.guard()
            return strict_json(data)
        except (OSError, ValueError, http.client.HTTPException, RecursionError):
            raise TrialError('Local request failed or response unavailable; no automatic retry') from None
        finally:
            conn.close()

    def models(self):
        data = self._request('/v1/models')
        rows = data.get('data') if isinstance(data,dict) else None
        if not isinstance(rows,list) or not 1 <= len(rows) <= 100:
            raise TrialError('No valid model catalog')
        ids = [r.get('id') if isinstance(r,dict) else None for r in rows]
        if any(not isinstance(i,str) or not 1 <= len(i) <= 200 or not i.isprintable() for i in ids) or len(set(ids)) != len(ids):
            raise TrialError('Invalid or ambiguous model catalog')
        return ids

    def chat(self, model, messages, max_tokens=1024, *, max_context_bytes=None):
        if not isinstance(model,str) or model not in self.models():
            raise TrialError('Requested model not in live catalog')
        if type(max_tokens) is not int or not 1 <= max_tokens <= 4096:
            raise TrialError('Invalid output budget')
        if not isinstance(messages,list) or not 1 <= len(messages) <= 32:
            raise TrialError('Invalid context')
        if any(not isinstance(m,dict) or set(m) != {'role','content'} or m['role'] not in ('system','user','assistant') or not isinstance(m['content'],str) for m in messages):
            raise TrialError('Invalid context message')
        if max_context_bytes is None:
            context_size = sum(len(m['content']) for m in messages)
            context_limit = MAX_CONTEXT
        else:
            if type(max_context_bytes) is not int or not 1 <= max_context_bytes <= MAX_REQUEST_BYTES:
                raise TrialError('Invalid context byte limit')
            context_size = sum(len(m['content'].encode('utf-8')) for m in messages)
            context_limit = max_context_bytes
        if context_size > context_limit:
            raise TrialError('Context exceeds trial budget; reset or shorten it')
        result = self._request('/v1/chat/completions', {'model':model,'messages':messages,'max_tokens':max_tokens,'stream':False})
        if not isinstance(result,dict) or result.get('model') != model:
            raise TrialError('Served model identity not confirmed')
        try:
            choice = result['choices'][0]
            msg = choice['message']
            content = msg['content']
            if msg.get('role') != 'assistant' or msg.get('tool_calls') or msg.get('function_call') or not isinstance(content,str) or not content.strip():
                raise ValueError()
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise TrialError('No valid text response; tools are disabled in this trial') from None
        return content


def read_reviewed_text(root, name):
    """Only a named text file in an explicitly selected private folder. No recursion."""
    root = Path(root).absolute()
    if root.resolve() != root or not root.is_dir():
        raise TrialError('Use an existing canonical owner folder')
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_. ]{0,119}',name) or '..' in name or name.endswith(('.', ' ')):
        raise TrialError('Invalid artifact name')
    if name.split('.')[0].rstrip(' ').upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
        raise TrialError('Reserved device name')
    p = root / name
    if p.suffix.lower() not in ('.txt','.md','.json','.csv','.log'):
        raise TrialError('Only plain text artifacts are supported here')
    if p.is_symlink() or p.resolve() != p or not p.is_file() or p.stat().st_nlink != 1:
        raise TrialError('Artifact unavailable or unsafe')
    with p.open('rb') as f:
        raw = f.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise TrialError('Artifact too large for trial')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise TrialError('Artifact is not UTF8 text') from None
    if any(ord(c)<32 and c not in '\t\n\r' for c in text):
        raise TrialError('Unexpected control characters')
    import hashlib
    return {'name':name,'sha256':hashlib.sha256(raw).hexdigest(),'text':text}
