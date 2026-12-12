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

import React, {useState, useRef} from 'react';
import {useAppApi, useChatLauncher, useNavigate} from '@codexcrew/app-sdk';
const h = React.createElement;
const labels={codex:'Codex CLI',claude:'Claude Code',deepseek:'DeepSeek Harness','deepseek-api':'DeepSeek API','freechain-api':'FreeChain',openai_compatible:'OpenAI Compatible API',grok_build:'Grok Build CLI',grok_bot:'Grok Bot',copilot:'GitHub Copilot',opencode:'OpenCode',antigravity:'Antigravity',kimi:'Kimi Code',goose:'Goose',pi:'Pi',strands:'Strands'};
const storageKey = 'core-bot:local-roster:v1';
function load() {
  try { const data = JSON.parse(localStorage.getItem(storageKey) || '[]');
    return Array.isArray(data) ? data.filter(v=>v && validKey(v.key) && typeof v.title==='string').slice(0,100).map(v=>({key:v.key,title:v.title.slice(0,80)})) : [];
  } catch { return []; }
}
// Text only local mode. Never forwards tool calls or a native chat history.
function BasaltChat({api}) {
  const [connected,setConnected]=useState(''),[messages,setMessages]=useState([]),[prompt,setPrompt]=useState(''),[busy,setBusy]=useState(false),[status,setStatus]=useState('Connect to your already running Basalt session.');
  const lock=useRef(false);
  async function perform(fn) {
    if(lock.current)return;lock.current=true;setBusy(true);
    try{await fn();}catch{setConnected('');setStatus('Connection or request not confirmed. If the saved session is missing or stale, run Connect_Basalt.cmd on the Basalt host. Check the server and permission state; do not retry a denial.');}finally{lock.current=false;setBusy(false);}
  }
  function connectLocal(){return perform(async()=>{
    setConnected('');setMessages([]);setStatus('Checking the existing private session and model catalog.');
    const r=await api.post('/api/apps/core-bot/basalt/connect',{});const id=localConnection(r);
    setConnected(id);setStatus('Authenticated model catalog confirmed. Send a message to test actual inference.');
  });}
  function send(){return perform(async()=>{
    if(!connected)return;
    let next;try{next=nextLocalHistory(messages,prompt);}catch{setStatus('Context limit reached. Clear the local conversation or shorten the message.');return;}
    setStatus('Waiting for the local model.');
    const r=await api.post('/api/apps/core-bot/basalt/chat',{connection_id:connected,messages:next});
    const content=localReply(r,connected);setMessages([...next,{role:'assistant',content}]);setPrompt('');setStatus('Local model response verified. No agent tools are enabled in this chat.');
  });}
  return h('section',{'aria-label':'Local Basalt chat',style:{border:'1px solid currentColor',borderRadius:8,padding:12,display:'flex',flexDirection:'column',gap:8}},
    h('h3',null,'Local Basalt chat'),h('p',null,`${basaltModel} | ${basaltBase}. Uses the existing private session reference. No downloads, cloud fallback, native history replay or tool execution.`),
    h('div',null,h('button',{type:'button',disabled:busy,onClick:connectLocal},'Connect existing Basalt'), ' ',h('button',{type:'button',disabled:busy,onClick:()=>{setConnected('');setMessages([]);setPrompt('');setStatus('Disconnected. Basalt remains running.');}},'Disconnect and clear')),
    h('p',{role:'status'},status),
    h('div',{role:'log',style:{maxHeight:'50vh',overflowY:'auto',overflowWrap:'anywhere',whiteSpace:'pre-wrap'}},...messages.map((m,i)=>h('p',{key:i},h('strong',null,m.role==='user'?'You: ':'Core Bot: '),m.content))),
    h('textarea',{value:prompt,disabled:!connected||busy,maxLength:12000,rows:4,'aria-label':'Local prompt',placeholder:'Ask Qwen',onChange:e=>setPrompt(e.target.value)}),
    h('button',{type:'button',disabled:!connected||busy||!prompt.trim(),onClick:send},busy?'Working…':'Send to local Qwen'),
    h('p',null,'For actual Agent Cursor and other tools, configure a native OpenAI Compatible API profile for Basalt. Profile ID: basalt. Base URL: '+basaltBase+'. Model: '+basaltModel+'. Store the current key only in the native secret vault. Verify the active profile and registered tools in the native chat before sending. Never use the default FreeChain profile for local work. This separate text chat never grants tools.'));
}
export default function CoreBot() {
  const api = useAppApi(); const launcher = useChatLauncher(); const navigate = useNavigate();
  const [bots, setBots] = useState(load); const [rows,setRows]=useState([]); const [title,setTitle] = useState('');
  const [active,setActive] = useState(''); const [provider,setChoice] = useState('');
  const [bound,setBound] = useState(''); const [consent,setConsent] = useState(false); const [busy,setBusy] = useState(false);
  const [memoryStatus,setMemoryStatus] = useState(null);
  const [ruleStatus,setRuleStatus] = useState(null);
  const [status,setStatus] = useState('Select a bot and confirm its provider.');
  const lock = useRef(false);
  function persist(next) {localStorage.setItem(storageKey,JSON.stringify(next));setBots(next);}
  async function run(fn) { if(lock.current) return; lock.current=true;setBusy(true);setBound('');
    try{await fn();}catch{setStatus('Request failed or delivery is uncertain. Check the native session before retrying.');}finally{lock.current=false;setBusy(false);} }
  function refresh() {return run(async()=>{setRows([]);setChoice('');setConsent(false);const latest=await fetchBackendStatus(api);setRows(latest);setStatus('Host provider status loaded. Installed is not authenticated inference.');});}
  function add() {return run(async()=>{
    if(bots.length>=100) throw new Error('Roster limit');
    const key=newKey(crypto.randomUUID());
    // Save the key before dispatch: a lost response must not orphan the known identifier.
    const next=[...bots,{key,title:title.trim().slice(0,80)}];
    if(!title.trim() || title.length>80 || /[\x00-\x1f\x7f]/.test(title)) throw new Error('Invalid title');
    persist(next); setActive(key);setMemoryStatus(null);setTitle('');setChoice('');setConsent(false);
    await createSlot(api,key,title);setStatus('Session created. Confirm a provider before chatting.');
  });}
  function auditMemory() {return run(async()=>{setMemoryStatus(null); if(!bots.some(b=>b.key===active))throw new Error('Unknown bot'); const r=await api.get(`/api/apps/core-bot/memory/status/${encodeURIComponent(active)}`); if(!r||!['healthy','needs_review','not_connected','unavailable'].includes(r.status))throw new Error('Invalid audit');setMemoryStatus(r);setStatus('Local catalog status loaded. Live source synchronization is not certified.');});}
  function auditRules() {return run(async()=>{setRuleStatus(null);const r=await api.get('/api/apps/core-bot/rules/status');if(!r||!['healthy','needs_review','not_connected','stale'].includes(r.status))throw new Error('Invalid rule audit');setRuleStatus(r);setStatus('Canonical rules audit loaded. The report is diagnostic only.');});}
  function confirm() {return run(async()=>{
    if(!consent || !bots.some(b=>b.key===active)) throw new Error('Unknown bot');
    // GET first: the host ownership gate is authoritative, not the local roster.
    const detail = await api.get(`/api/chat/slots/${encodeURIComponent(active)}?limit=1`);
    if (detail?.key !== active) throw new Error('Slot mismatch');
    const latest=await fetchBackendStatus(api);setRows(latest);
    const allowed=latest.filter(r=>r.available).map(r=>r.id);
    await setProvider(api,active,provider,allowed);setBound(active);setStatus('Provider binding confirmed at this time. Use the native chat to check the served model. Live inference is not yet verified.');
  });}
  return h('section',{style:{display:'flex',flexDirection:'column',gap:12,padding:16,minHeight:'70vh'}},
    h('h2',null,'Core Bot'),h(BasaltChat,{api}),h('h3',null,'Native agent chats'),h('p',null,'Load the authenticated host catalog. Missing or denied providers stay disabled.'),
    h('button',{type:'button',disabled:busy,onClick:refresh},'Refresh host providers'),
    h('div',null,h('input',{value:title,maxLength:80,placeholder:'Bot name','aria-label':'Bot name',disabled:busy,onChange:e=>setTitle(e.target.value)}),
      h('button',{type:'button',disabled:busy||!title.trim(),onClick:add},'Create bot')),
    h('label',null,'Bot ',h('select',{value:active,disabled:busy,onChange:e=>{setActive(e.target.value);setMemoryStatus(null);setChoice('');setBound('');setConsent(false);}},h('option',{value:''},'Select bot'),...bots.map(b=>h('option',{key:b.key,value:b.key},b.title)))),
    h('label',null,'Provider ',h('select',{value:provider,disabled:busy||!active,onChange:e=>{setChoice(e.target.value);setBound('');setConsent(false);}},h('option',{value:''},'Select provider'),...rows.map(p=>h('option',{key:p.id,value:p.id,disabled:!p.available},`${labels[p.id]||p.id} (${p.status})`)))),
    provider==='openai_compatible'?h('p',{role:'note'},'A backend binding alone does not select Basalt. The native host can fall back to its default profile when the profile ID is missing. Verify the exact Basalt profile, model and loopback URL before sending any message.'):null,
    h('label',null,h('input',{type:'checkbox',checked:consent,disabled:busy||!provider,onChange:e=>setConsent(e.target.checked)}),' I approve the selected provider receiving this chat history. A provider change can replay prior context.'),
    h('button',{type:'button',disabled:busy||!active||!provider||!consent||!rows.some(r=>r.id===provider&&r.available),onClick:confirm},'Confirm provider'),
    h('p',{role:'status'},status),
    // Native composer owns approval and provider display. No unattended send.
    bound===active&&active?h('p',null,'Open the native session to verify its current provider and model before sending.'):null,
    bound===active&&active?h('button',{type:'button',onClick:()=>launcher.openChat({slotKey:active,autoSend:false})},'Open native chat and owner approvals'):null,
    h('section',{'aria-label':'Agent Cursor'},h('h3',null,'Agent Cursor'),h('p',null,'Use the existing registered Crew Agent Cursor app. Availability and permission are verified in the native chat, not assumed here.'),h('button',{type:'button',onClick:()=>navigate(cursorRoute)},'Open Agent Cursor settings'),h('button',{type:'button',disabled:busy||!active||bound!==active,onClick:()=>launcher.openChat(cursorDraft(active))},'Prepare cursor test in native chat'),h('p',null,'The test opens an unsent draft. Review and send it only when ready. No automatic desktop access.')),
    h('section',{'aria-label':'Memory and learning'},h('h3',null,'Memory and learning'),h('p',null,'Use the host memory and skill review screens. The rules and knowledge catalog require a reviewed host synchronization adapter.'),h('button',{type:'button',disabled:busy||!active,onClick:auditMemory},'Check local catalog'),memoryStatus?h('p',{role:'status'},`Catalog: ${memoryStatus.status}. ${memoryStatus.audit?.records??0} indexed records. ${memoryStatus.audit?.pending??0} pending proposals. Live source sync unverified.`):null,memoryStatus&&Array.isArray(memoryStatus.categories)?h('ul',null,...memoryStatus.categories.map(r=>h('li',{key:r.category},`${r.category}: ${r.count}`))):null,h('button',{type:'button',onClick:()=>navigate('/settings/overview?view=memory&focus=lessons')},'Review native memory and lessons'),h('button',{type:'button',onClick:()=>navigate('/capabilities?tab=skills')},'Review native skills')),
    h('section',{'aria-label':'Canonical rules'},h('h3',null,'Canonical rules'),h('p',null,'Bot Mind is the authority. Bot Rules is an export, not a second instruction source.'),h('button',{type:'button',disabled:busy,onClick:auditRules},'Check canonical rules'),ruleStatus?h('p',{role:'status'},`Rules: ${ruleStatus.status}. ${ruleStatus.approved??0} approved. ${ruleStatus.duplicates??0} duplicate groups. ${ruleStatus.missing??0} missing, ${ruleStatus.changed??0} changed and ${ruleStatus.extra??0} extra export entries.`):null),
    h('p',null,'Grok Build CLI and Grok Bot are separate integrations. The hosted Bot uses the advisory MCP bridge. Unregistered CLI and API choices are not offered as working native providers. No automatic fallback.'));
}
