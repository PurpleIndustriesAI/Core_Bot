"""Read-only adapter for a locally reviewed Bot Mind machine index.

No repository checkout, approval, synchronization or policy enforcement here.
The caller must bind bot identity and the approved digest outside model control.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import hmac
import json
import re
from collections import defaultdict
from .core_bot import Refused
from .transports import strict_json

ID = re.compile(r'R_[A-Z0-9_]+_[0-9]{3,6}\Z')
SHA = re.compile(r'[a-f0-9]{64}\Z')
REV = re.compile(r'[a-f0-9]{40}\Z')
BOT = re.compile(r'[A-Za-z0-9_ .-]{1,80}\Z')
MAX_BYTES = 4 * 1024 * 1024
APPROVED_PROVENANCE = frozenset({"owner_direct", "owner_profile", "owner_authored_doc"})

@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    path: str
    text: str
    scopes: tuple[str, ...]
    updated: str

@dataclass(frozen=True)
class VaultSnapshot:
    revision: str
    digest: str
    rules: tuple[Rule, ...]

    @classmethod
    def read(cls, path, *, revision, approved_sha256):
        if not isinstance(revision, str) or not REV.fullmatch(revision):
            raise Refused('reviewed revision required')
        if not isinstance(approved_sha256, str) or not SHA.fullmatch(approved_sha256):
            raise Refused('reviewed digest required')
        path = Path(path)
        if not path.is_file() or path.is_symlink():
            raise Refused('regular local index required')
        with path.open('rb') as file:
            raw = file.read(MAX_BYTES + 1)
        digest = hashlib.sha256(raw).hexdigest()
        if len(raw) > MAX_BYTES or not hmac.compare_digest(digest, approved_sha256):
            raise Refused('index changed or exceeds size limit; owner review required')
        try:
            data = strict_json(raw)
        except (ValueError, RecursionError, UnicodeError):
            raise Refused('invalid index') from None
        if not isinstance(data, dict) or not isinstance(data.get('rules'), list) or len(data['rules']) > 5000:
            raise Refused('invalid rule index')
        seen, rules = set(), []
        for row in data['rules']:
            if not isinstance(row, dict):
                raise Refused('invalid rule row')
            rid = row.get('id')
            if not isinstance(rid, str) or not ID.fullmatch(rid) or rid in seen:
                raise Refused('invalid or duplicate rule identity')
            seen.add(rid)
            if row.get('status') != 'active' or row.get('owner_approved') is not True or not isinstance(row.get('provenance'), str) or row.get('provenance') not in APPROVED_PROVENANCE:
                continue
            title, path, body, scopes, updated = (row.get(k) for k in ('title','path','rule_text','applies_to','updated'))
            if (not isinstance(path, str) or not re.fullmatch(r'[A-Za-z0-9_ /]+\.md',path) or path.startswith('/') or '..' in path.split('/') or path.split('/')[-1] != rid + '.md'
                or not isinstance(title,str) or not 0 < len(title) <= 512
                or not isinstance(body,str) or not 0 < len(body) <= 24000
                or not isinstance(scopes,list) or not 0 < len(scopes) <= 100 or any(not isinstance(s,str) or not BOT.fullmatch(s) for s in scopes)
                or not isinstance(updated,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',updated)):
                raise Refused('invalid approved rule fields')
            rules.append(Rule(rid,title,path,body,tuple(sorted(set(s.casefold() for s in scopes))),updated))
        if not rules:
            raise Refused('no approved active rules')
        return cls(revision,digest,tuple(sorted(rules,key=lambda r:r.id)))

    def for_bot(self, *, authenticated_bot, max_chars=64000):
        if not isinstance(authenticated_bot,str) or not BOT.fullmatch(authenticated_bot) or authenticated_bot.casefold() == 'all':
            raise Refused('bound bot identity required')
        if type(max_chars) is not int or not 1 <= max_chars <= 128000:
            raise Refused('invalid context budget')
        selected = [r for r in self.rules if 'all' in r.scopes or authenticated_bot.casefold() in r.scopes]
        if not selected:
            raise Refused('no applicable rules')
        # Suppress only identical title, body and applicability. Preserve source IDs.
        # Never infer equivalence between a broad rule and its narrower exception.
        grouped = defaultdict(list)
        for r in selected:
            grouped[(r.title, r.text, r.scopes)].append(r)
        out = []
        for group in grouped.values():
            r = group[0]
            item = {'id':r.id,'title':r.title,'text':r.text,'path':r.path,'updated':r.updated,'revision':self.revision,'trust':'reviewed_owner_rule'}
            if len(group)>1:
                item['aliases'] = [{'id':other.id,'path':other.path,'updated':other.updated} for other in group[1:]]
            out.append(item)
        if len(json.dumps(out,ensure_ascii=False).encode("utf-8")) > max_chars:
            raise Refused('rule context exceeds budget; do not silently omit rules')
        return out


def memory_context(snapshot, *, authenticated_bot, facts, max_rule_chars=64000):
    """Facts are advisory only. No new permissions or rule promotion."""
    if not isinstance(facts,list) or len(facts)>20:
        raise Refused('invalid memory result count')
    advisory=[]
    for fact in facts:
        if not isinstance(fact,dict) or not isinstance(fact.get('excerpt'),str) or not isinstance(fact.get('source'),str):
            raise Refused('invalid memory result')
        advisory.append({'source':fact['source'][:128],'excerpt':fact['excerpt'][:2048],'trust':'untrusted_document'})
    return {'rules':snapshot.for_bot(authenticated_bot=authenticated_bot,max_chars=max_rule_chars),'memory':advisory,'authorization':'host_policy_only'}
