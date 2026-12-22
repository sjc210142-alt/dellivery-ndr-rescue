const $ = id => document.getElementById(id);
const statusNames = {collecting:'Awaiting reply',confirming:'Confirm details',applying:'Write pending',human:'Needs a human',resolved:'Resolved',returned:'Return confirmed',opted_out:'Opted out',closed_abuse:'Closed · abuse'};
const langs = {en:'English',hi:'हिन्दी',hinglish:'Hinglish',ta:'தமிழ்'};
let selected = null, current = null, busy = false, refreshInFlight = false;
const el = (tag, cls, text) => {const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
const time = value => new Date(value*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
async function api(path, options={}) {
 const res = await fetch(path,{...options,headers:{'Content-Type':'application/json',...options.headers}});
 const data = await res.json();
 if(res.status===401){if(!$('login').open)$('login').showModal();throw new Error('Sign in to continue.');}
 if(!res.ok)throw new Error((data.error||'Request failed').replaceAll('_',' '));
 return data;
}
function error(message){$('error').textContent=message;$('error').classList.toggle('hidden',!message);}
function badge(status){return el('span','badge '+status,statusNames[status]||status);}
async function refresh(){
 if(refreshInFlight||$('login').open)return;
 refreshInFlight=true;
 try{
  const q=new URLSearchParams({q:$('search').value,status:$('status').value,language:$('language').value});
  const [list,metrics,health]=await Promise.all([api('/api/ops/conversations?'+q),api('/api/ops/metrics'),api('/healthz')]);
  $('mode-banner').textContent=health.mode==='demo'?'SIMULATOR MODE · Synthetic shipments and a local TMS. No real customers are contacted.':'TMS SANDBOX · Live sandbox write-backs. Customer outreach uses this web-chat channel.';
  $('mode-sidebar').textContent=(health.mode==='demo'?'Local simulator':'Connected sandbox')+' · '+(health.intent_mode==='llm_assisted'?'AI assisted':'Rules baseline');
  $('m-contacted').textContent=metrics.contacted;$('m-replied').textContent=`${metrics.replied} customers replied`;
  $('m-resolved').textContent=metrics.resolved;$('m-rescued').textContent=metrics.rescued;
  $('m-rate').textContent=`${metrics.rescued_pct}% of NDRs · not verified deliveries`;
  $('m-time').textContent=metrics.mean_resolution_seconds===null?'—':metrics.mean_resolution_seconds<60?metrics.mean_resolution_seconds+'s':Math.round(metrics.mean_resolution_seconds/60)+'m';
  $('m-cost').textContent=metrics.cost_configured&&metrics.cost_per_scheduled_rescue_inr!==null?`₹${metrics.cost_per_scheduled_rescue_inr.toFixed(2)} / scheduled rescue`:'Cost tracking not configured';
  $('queue-count').textContent=metrics.total;$('row-count').textContent=`(${list.items.length})`;
  $('queue-summary').textContent=`${list.items.length} matching shipments`;
  $('rows').replaceChildren();
  for(const row of list.items){
   const button=el('button','queue-row'+(row.id===selected?' selected':''));
   const left=el('div','row-left');left.append(el('strong','awb',row.awb));
   left.append(el('span','reason',row.reason.replaceAll('_',' ').toLowerCase()));
   left.append(el('span','row-meta',row.brand+' · '+(langs[row.language]||row.language)));
   const right=el('div','row-right');right.append(badge(row.status),el('small','muted',time(row.updated)));
   button.append(left,right);button.addEventListener('click',()=>{selected=row.id;loadDetail();refresh();});$('rows').append(button);
  }
  if(!list.items.length)$('rows').append(el('div','empty','No shipments match these filters.'));
  $('connection').textContent='Updated '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});$('live-dot').className='online';
  $('sync').textContent=metrics.jobs.polling?'Syncing…':'Sync NDR events';$('sync').disabled=metrics.jobs.polling;
  if(metrics.jobs.last_error)error('Sync needs attention: '+metrics.jobs.last_error.replaceAll('_',' '));else error('');
  if(selected)await loadDetail();
 }catch(e){error(e.message);$('connection').textContent='Connection interrupted';$('live-dot').className='';}
 finally{refreshInFlight=false;}
}
async function loadDetail(){
 if(!selected)return;const id=selected;
 try{
  const data=await api('/api/ops/conversations/'+id);if(selected!==id)return;current=data;
  $('detail-empty').classList.add('hidden');$('detail-content').classList.remove('hidden');
  $('d-brand').textContent=data.brand;$('d-awb').textContent=data.awb;$('d-language').textContent=langs[data.language]||data.language;
  $('d-status').className='badge '+data.status;$('d-status').textContent=statusNames[data.status]||data.status;
  $('customer-link').href='/chat#'+data.id;
  const container=$('messages'),nearBottom=container.scrollTop+container.clientHeight>=container.scrollHeight-80;
  container.replaceChildren();
  for(const m of data.messages){const b=el('div','bubble '+m.role);b.append(el('span','message-role',m.role==='assistant'?'Delivery assistant':m.role==='operator'?'Operations':'Customer'),el('p','',m.text),el('small','message-time',time(m.created)));container.append(b);}
  if(nearBottom)container.scrollTop=container.scrollHeight;
  const isHuman=data.status==='human',closed=['resolved','returned','opted_out','closed_abuse'].includes(data.status);
  $('takeover').textContent=isHuman?'Resume agent':'Take over';$('takeover').disabled=closed||busy;
  $('takeover-label').textContent=isHuman?'You’re in control. Agent replies are paused.':closed?'Conversation closed':data.status==='applying'?'A confirmed write is awaiting acknowledgement.':'Agent is handling this conversation';
  $('operator-form').classList.toggle('hidden',!isHuman);
  $('timeline').replaceChildren();for(const entry of data.timeline){const li=el('li');li.append(el('span','timeline-time',time(entry.created)),el('strong','',entry.kind.replaceAll('.',' · ').replaceAll('_',' ')));const info=JSON.parse(entry.detail);if(Object.keys(info).length)li.append(el('small','',Object.entries(info).map(([k,v])=>k+': '+(Array.isArray(v)?v.join(', '):v)).join(' · ')));$('timeline').append(li);}
  $('writes').replaceChildren();if(!data.operations.length)$('writes').append(el('div','empty','No write-back yet. A customer must confirm an action first.'));
  for(const op of data.operations){const card=el('article','write-card');card.append(el('strong','',op.action),el('span','badge '+(op.status==='succeeded'?'resolved':'applying'),op.status),el('code','',op.id),el('small','',`${op.attempts} dispatch round(s) · stable idempotency key`));if(op.error_code)card.append(el('small','error-text',op.error_code));$('writes').append(card);}
 }catch(e){error(e.message);}
}
for(const id of ['search','status','language'])$(id).addEventListener(id==='search'?'input':'change',()=>refresh());
$('refresh').addEventListener('click',refresh);
$('sync').addEventListener('click',async()=>{try{await api('/api/ops/poll',{method:'POST',body:'{}'});refresh();}catch(e){error(e.message);}});
$('nav-queue').addEventListener('click',()=>{$('status').value='';refresh();});
$('nav-human').addEventListener('click',()=>{$('status').value='human';refresh();});
$('nav-pending').addEventListener('click',()=>{$('status').value='applying';refresh();});
document.querySelectorAll('.tab').forEach(tab=>tab.addEventListener('click',()=>{document.querySelectorAll('.tab').forEach(t=>{t.classList.toggle('active',t===tab);t.setAttribute('aria-selected',String(t===tab));});document.querySelectorAll('.tab-panel').forEach(p=>p.classList.toggle('hidden',p.id!==tab.dataset.panel+'-panel'));}));
$('takeover').addEventListener('click',async()=>{if(!current||busy)return;busy=true;try{await api('/api/ops/conversations/'+current.id+'/takeover',{method:'POST',body:JSON.stringify({enabled:current.status!=='human'})});await refresh();}catch(e){error(e.message);}finally{busy=false;loadDetail();}});
$('operator-form').addEventListener('submit',async e=>{e.preventDefault();if(!current||busy)return;busy=true;try{await api('/api/ops/conversations/'+current.id+'/messages',{method:'POST',body:JSON.stringify({text:$('operator-text').value})});$('operator-text').value='';await loadDetail();}catch(e){error(e.message);}finally{busy=false;}});
$('login-form').addEventListener('submit',async e=>{e.preventDefault();try{await api('/api/session',{method:'POST',body:JSON.stringify({token:$('token').value})});$('token').value='';$('login').close();refresh();}catch(e){$('login-error').textContent=e.message;}});
refresh();setInterval(refresh,5000);
