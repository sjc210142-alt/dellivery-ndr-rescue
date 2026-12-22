const $=id=>document.getElementById(id),cid=location.hash.slice(1);
// A pasted chat link can change only the fragment without loading a new page.
// Reload so the visible conversation and message destination always agree.
window.addEventListener('hashchange',()=>location.reload());
let busy=false,lastId=0;
const make=(tag,cls,text)=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e;};
function error(text){$('chat-error').textContent=text;$('chat-error').classList.toggle('hidden',!text);}
async function request(path,options={}){const r=await fetch(path,{...options,headers:{'Content-Type':'application/json',...options.headers}});const d=await r.json();if(!r.ok)throw Error((d.error||'Connection error').replaceAll('_',' '));return d;}
async function refresh(){
 if(!/^[a-f0-9-]{36}$/.test(cid)){error('This chat link is incomplete. Open a customer chat from the rescue desk.');$('chat-send').disabled=true;return;}
 try{const data=await request('/api/chat/'+cid);document.documentElement.lang=data.language==='hinglish'?'hi-Latn':data.language;
  $('chat-status').textContent=data.status==='human'?'An operations teammate is handling this chat':data.status==='applying'?'Checking your transport-system update…':data.status==='opted_out'?'Messages stopped':'Here to help with your delivery';
  const container=$('chat-messages'),nearBottom=container.scrollTop+container.clientHeight>=container.scrollHeight-100;
  for(const m of data.messages){if(m.id<=lastId)continue;const bubble=make('div','bubble '+m.role,'');bubble.append(make('p','',m.text),make('small','message-time',new Date(m.created*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})));container.append(bubble);lastId=m.id;}
  if(nearBottom)container.scrollTop=container.scrollHeight;
  if(['opted_out','closed_abuse','returned'].includes(data.status)){$('chat-input').disabled=true;$('chat-send').disabled=true;document.querySelector('.quick-replies').classList.add('hidden');}
 }catch(e){error(e.message);}
}
async function send(text){if(busy||!text.trim())return;busy=true;$('chat-send').disabled=true;$('chat-send').textContent='Sending…';error('');
 try{await request('/api/chat/'+cid+'/messages',{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({text})});$('chat-input').value='';await refresh();}catch(e){error(e.message);}finally{busy=false;$('chat-send').textContent='Send';if(!$('chat-input').disabled)$('chat-send').disabled=false;}}
$('chat-form').addEventListener('submit',e=>{e.preventDefault();send($('chat-input').value);});
document.querySelectorAll('[data-reply]').forEach(b=>b.addEventListener('click',()=>send(b.dataset.reply)));
request('/healthz').then(h=>{$('chat-mode').textContent=h.mode==='demo'?'DEMO · Synthetic shipment, no real delivery':'TMS SANDBOX · Test shipment';}).catch(()=>{});
refresh();setInterval(refresh,3000);
