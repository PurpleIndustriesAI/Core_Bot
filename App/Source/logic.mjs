export const PREFIX = 'corebot_';
export const validKey = k => typeof k === 'string' && /^corebot_[a-f0-9]{32}$/.test(k);
export const validProvider = p => typeof p === 'string' && /^[a-zA-Z0-9_-]{1,80}$/.test(p);
export function newKey(uuid) {
  const k = PREFIX + uuid.replaceAll('-', '').toLowerCase();
  if (!validKey(k)) throw new Error('Invalid session identifier');
  return k;
}
export function registryRows(rows) {
  if (!Array.isArray(rows)) throw new Error('Invalid registry');
  return [...new Set(rows.filter(validProvider))].sort().map(id => ({id, label: id.replaceAll('_',' ')}));
}
export function ownedRows(payload, knownKeys) {
  const rows = Array.isArray(payload) ? payload : payload?.slots;
  if (!Array.isArray(rows)) throw new Error('Invalid slot list');
  return rows.filter(r => r && validKey(r.key) && knownKeys.has(r.key));
}
export async function createSlot(api, key, title) {
  if (!validKey(key) || typeof title !== 'string' || !title.trim() || title.length > 80 || /[\x00-\x1f\x7f]/.test(title)) throw new Error('Invalid bot title or key');
  const r = await api.post('/api/chat/slots', {name:key, title:title.trim(), memory_mode:'persistent', no_session_folder:true});
  if (r?.key !== key) throw new Error('Session creation not confirmed');
  return r;
}
export async function setProvider(api, key, provider, registry) {
  if (!validKey(key) || !validProvider(provider) || !registry.includes(provider)) throw new Error('Provider not in host registry');
  const path = `/api/chat/slots/${encodeURIComponent(key)}`;
  const r = await api.post(`${path}/provider`, {provider});
  if (r?.ok !== true || r.provider !== provider) throw new Error('Provider switch not confirmed');
  const detail = await api.get(`${path}?limit=1`);
  if (detail?.key !== key) throw new Error('Session readback not confirmed');
  // slot_projection.py emits acp_backend in GET /api/chat/slots.
  const list = await api.get('/api/chat/slots');
  const matches = ownedRows(list, new Set([key]));
  const actual = matches.length === 1 ? matches[0].acp_backend : undefined;
  if (actual !== provider) throw new Error('Provider readback not confirmed');
  return provider;
}
// Authoritative live readiness, not a hard coded provider inventory. Unknown,
// uninstalled, policy refused and restart-required entries are never selectable.
export function parseBackendStatus(payload) {
  if (payload?.per_chat_providers !== true || !Array.isArray(payload.backends) || payload.backends.length > 256) throw new Error('Invalid provider status');
  const seen=new Set();
  return payload.backends.map(r=>{
    if(!r || !validProvider(r.id) || seen.has(r.id) || typeof r.selectable!=='boolean' || !['installed','missing','unknown'].includes(r.installed) || typeof r.restart_required!=='boolean') throw new Error('Invalid provider row');
    seen.add(r.id);
    // Stored Kiro ID differs from the runtime wire ID. Explicit readback is
    // ambiguous on this host; leave it for the native owner provider control.
    return {id:r.id,available:r.id!=='kiro' && r.selectable && r.installed==='installed' && !r.restart_required,
      status:r.id==='kiro'?'Use native Kiro selector':!r.selectable?'Unavailable or policy denied':r.restart_required?'Restart required':r.installed==='missing'?'Not installed':r.installed==='unknown'?'Install status unknown':'Installed; inference unverified'};
  }).sort((a,b)=>a.id.localeCompare(b.id));
}
export async function fetchBackendStatus(api) {
  return parseBackendStatus(await api.get('/api/acp-backends',{redirect:'error'}));
}

// Use the host's actual registered MCP session. No additional app API grants.
export const cursorRoute='/apps/crew-agent-cursor';
export function cursorDraft(key) {
  if (!validKey(key)) throw new Error('Invalid bot session');
  return {slotKey:key,autoSend:false,message:'Use the installed crew-agent-cursor skill and registered MCP tools only. Start with cursor_status. Require version 0.1.7 or newer, ready true and paused false. Ask me for the exact existing target application and harmless authorized action if not supplied. Take a fresh cursor_snapshot and use only its current element indices. Verify the resulting state with a fresh snapshot. A missing tool, denial, manual Stop or unknown effect must not trigger another input route. Do not change trust, Computer Use or caller identity. Never launch, drag or activate a window to obtain access. End your own session using cursor_end_session. Report evidence and limitations.'};
}

export const basaltModel='qwen4-35b-a3b';
export const basaltBase='http://127.0.0.1:8080/v1';
export function localConnection(r) {
  if(r?.status!=='connected'||r.model!==basaltModel||typeof r.connection_id!=='string'||!/^[a-f0-9]{64}$/.test(r.connection_id)) throw Error('Local connection not verified');
  return r.connection_id;
}
export function localReply(r,id) {
  if(r?.status!=='complete'||r.model!==basaltModel||r.connection_id!==id||typeof r.content!=='string'||!r.content.trim()||r.content.length>2097152) throw Error('Local response not verified');
  return r.content;
}
export function nextLocalHistory(rows,prompt) {
  if(!Array.isArray(rows)||rows.length%2!==0||rows.length>=30||typeof prompt!=='string'||!prompt.trim())throw Error('Invalid or full chat');
  const next=[...rows,{role:'user',content:prompt.trim()}];
  if(next.some((r,i)=>r?.role!==(i%2===0?'user':'assistant')||typeof r.content!=='string')||next.reduce((n,r)=>n+r.content.length,0)>23000)throw Error('Context limit; clear the conversation');
  return next;
}
