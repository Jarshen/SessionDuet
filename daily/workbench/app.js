'use strict';
const $=s=>document.querySelector(s), modal=$('#modal'), menu=$('#menu'), feed=$('#feed'), db=$('#dialogbody'), actions=$('#actions');
const token=location.hash.slice(1)||sessionStorage.ccbridge;
sessionStorage.ccbridge=token;history.replaceState(null,'','/');
let key=localStorage.lastPair||'', data={}, view='stream', filter='', generation=0, pending=false, wizard=null, expanded=new Set(), limit=50, toastId;
const names={neon:'Neon',astra:'Astra',opus:'Opus'};
const states={queued:'等待投递',sending:'提交中',submitted:'已提交',closed:'已核对',unknown:'结果待核对',failed:'投递失败',cancelled:'已取消',received:'已接收',notified:'已通知',returned:'已回传',submitting:'提交中',returning:'回传中',awaiting_reply:'等待回复'};
let groupId='',startDate='',endDate='',starred=false;
const shapes={
 star:'<path d="M12 2 15 8.5 22 9.4 17 14.4 18.2 21.4 12 18 5.8 21.4 7 14.4 2 9.4 9 8.5Z"/>',
 neon:'<path fill="currentColor" stroke="none" d="M12 0 C14 8 15 10 24 12 C15 14 14 16 12 24 C10 16 9 14 0 12 C9 10 10 8 12 0"/>',
 astra:'<path stroke-width="2" d="m12 1 2.8 4.2 4.9-1.1-1 5 4.3 2.9-4.3 2.9 1 5-4.9-1.1L12 23l-2.8-4.2-4.9 1.1 1-5L1 12l4.3-2.9-1-5 4.9 1.1Z"/>',
 opus:'<circle cx="12" cy="12" r="6"/><path d="M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4"/>',
 folder:'<path d="M2 6a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2Z"/>',
 plus:'<path d="M12 2v20M2 12h20"/>', arrow:'<path d="M5 19 19 5M6 5h13v13"/>',
 close:'<path d="M6 6l12 12M6 18 18 6"/>', more:'<g fill="currentColor" stroke="none"><circle cx="4" cy="12" r="1.9"/><circle cx="12" cy="12" r="1.9"/><circle cx="20" cy="12" r="1.9"/></g>',
 gear:'<path d="m9 2-1 3-3 .4-2 3.4 1.6 2.8-.1 1.1L3 15.3l2 3.4 3 .4 1 2.9h6l1-2.9 3-.4 2-3.4-1.6-2.8.1-1.1L21 8.8l-2-3.4-3-.4-1-3Z"/><circle cx="12" cy="12" r="3.6"/>',
 filter:'<path d="M3 4h18l-7 9v7l-4-2v-5Z"/>', search:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
 check:'<path d="m5 12 5 5L20 6"/>',next:'<path d="m9 5 7 7-7 7"/>',down:'<path d="m5 9 7 7 7-7"/>',
 photo:'<rect x="2" y="3" width="20" height="18" rx="3"/><circle cx="9" cy="9" r="2"/><path d="m5 21 10-10 7 7"/>',
 video:'<path d="M6 3v18l15-9Z"/>',doc:'<path d="M5 2h9l5 5v15H5ZM13 2v6h6M9 12h6m-6 4h6"/>',
 drawer:'<rect x="2" y="4" width="20" height="16" rx="3"/><path d="M9 4v16"/>',pause:'<path d="M8 5v14M16 5v14"/>',
 copy:'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V3H3v12h2"/>',swap:'<path d="M3 7h18l-4-4M21 17H3l4 4"/>'
};
function icon(name){const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('stroke','currentColor');s.setAttribute('stroke-width','1.75');s.setAttribute('fill','none');s.setAttribute('stroke-linejoin','round');s.setAttribute('stroke-linecap','round');s.setAttribute('aria-hidden','true');s.innerHTML=shapes[name];return s}
function el(tag,cls='',txt=''){let n=document.createElement(tag);n.className=cls;n.textContent=txt;return n}
function avatar(kind){let n=el('span','avatar '+kind);n.append(icon(kind));return n}
function btn(txt,fn,cls='btn',ic=''){let b=el('button',cls,txt);if(ic)b.prepend(icon(ic));b.onclick=()=>run(fn);return b}
function mini(label,ic,fn){let b=btn('',()=>fn(b),'icon',ic);b.title=label;b.setAttribute('aria-label',label);return b}
function note(s){clearTimeout(toastId);let n=$('#toast');n.textContent=s;n.hidden=false;toastId=setTimeout(()=>n.hidden=true,3400)}
function error(e){let msg=e.message||String(e);if(modal.open){let p=db.querySelector('.problem')||el('p','problem');p.textContent=msg;db.append(p)}else note(msg)}
async function run(fn){try{await fn()}catch(e){error(e)}}
async function api(act,extra={}){
 const r=await fetch('/api',{method:'POST',headers:{'Authorization':token,'Content-Type':'application/json'},body:JSON.stringify({act,key,expected:data.selected?.pair,...extra})});
 if(!r.ok)throw Error('连接失效，请重新打开协作台');
 const v=await r.json();if(!v.ok)throw Error(v.error);return v.result
}
function hideMenu(){menu.hidden=true;menu.replaceChildren()}
function pop(anchor,items){
 if(!menu.hidden&&menu.anchor===anchor){hideMenu();return}
 menu.anchor=anchor;menu.replaceChildren();
 for(const item of items.filter(Boolean)){
  const [label,ic,fn,cls]=item;
  menu.append(btn(label,()=>{hideMenu();return fn()},cls||'',ic))
 }
 menu.hidden=false;
 const rect=anchor.getBoundingClientRect();
 menu.style.left=Math.max(6,Math.min(innerWidth-menu.offsetWidth-8,rect.right-menu.offsetWidth))+'px';
 menu.style.top=Math.max(6,Math.min(innerHeight-menu.offsetHeight-8,rect.bottom+4))+'px';
 menu.querySelector('button').focus({preventScroll:true});
}
document.addEventListener('pointerdown',e=>{if(!menu.contains(e.target)&&!menu.anchor?.contains(e.target))hideMenu()});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){hideMenu();drawer(false)}
 if(!modal.open&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'&&data.selected){e.preventDefault();$('#find').select()}
});
feed.onscroll=()=>{hideMenu();if(feed.scrollTop<40)$('#unseen').hidden=true};
function dialog(title,wide=false){
 hideMenu();$('#dialogtitle').textContent=title;modal.classList.toggle('wide',wide);db.replaceChildren();actions.replaceChildren();
 if(!modal.open)modal.showModal();
 modal.scrollTop=0;
}
function close(){modal.close()}
modal.onclose=()=>wizard=null;
function confirmAction(title,explain,label,fn,danger=false){
 dialog(title);db.append(el('p','',explain));
 const ok=btn(label,async()=>{ok.disabled=true;try{await fn();close();await refresh()}finally{ok.disabled=false}},danger?'btn danger':'btn primary');
 actions.append(btn('取消',close),ok)
}
function option(title,text,ic,fn){
 let b=btn('',fn,'option'), d=el('div');d.append(el('strong','',title),el('small','',text));
 b.append(avatar(ic),d,icon('next'));return b
}
function drawer(on){$('aside').classList.toggle('visible',on);$('#overlay').hidden=!on}
function when(t,full=false){const d=new Date(t*1000);let tm=d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false});return !full&&d.toDateString()===new Date().toDateString()?tm:d.toLocaleDateString('zh-CN')+' '+tm}
function problem(r){return ['unknown','failed'].includes(r.state)||r.state==='sending'&&r.note&&Number(r.note)<Date.now()/1000-90}
function newPair(){
 drawer(false);dialog('新建配对');
 db.append(el('p','muted','选择与 Astra 一起工作的搭档。'),
 option('Neon × Astra','选择本地项目，连接 Antigravity 与 Codex Desktop。','neon',pick),
 option('Opus × Astra','连接已有的 Claude Code 与 Codex Desktop 会话。','opus',()=>opusPair()));
}
function astraPicker(select,changed){
 const search=el('input','astraSearch'),hint=el('div','muted astraPath');
 search.type='search';search.autocomplete='off';search.placeholder='搜索所有目录的会话名、路径或编号';
 search.setAttribute('aria-label','搜索 Astra 会话');
 select.before(search);select.after(hint);
 let rows=[],home='',chosen='',initialized=false;
 const normalize=value=>value.replaceAll('/','\\').toLowerCase();
 const current=()=>rows.find(row=>row.id===select.value);
 function show(){
  const row=current();
  hint.textContent=row?row.cwd:select.options.length>1?'可选择其他目录的 Astra 会话。':'';
  changed()
 }
 function fill(auto=false){
  const query=normalize(search.value.trim());
  const visible=rows.filter(row=>!query||[row.title,row.cwd,row.id].some(value=>normalize(value).includes(query)));
  const groups=new Map();
  for(const row of visible){
   const path=normalize(row.cwd);
   if(!groups.has(path))groups.set(path,[]);
   groups.get(path).push(row)
  }
  const local=groups.get(home)||[];
  const empty=rows.length?'没有匹配的会话':'暂无未配对的会话';
  select.replaceChildren(new Option(visible.length?'请选择会话':empty,''));
  for(const [path,items] of [...groups].sort(([a],[b])=>Number(b===home)-Number(a===home))){
   const group=el('optgroup');group.label=path===home?'当前目录':items[0].cwd;
   for(const row of items){
    const option=new Option(row.title+' · '+row.id.slice(-6),row.id);
    option.title=row.cwd+'\n'+row.id;group.append(option)
   }
   select.append(group)
  }
  if(auto&&!chosen&&!query&&local.length===1)chosen=local[0].id;
  select.value=visible.some(row=>row.id===chosen)?chosen:'';
  select.disabled=!visible.length;show()
 }
 select.onchange=()=>{chosen=select.value;show()};
 search.oninput=()=>{chosen='';fill()};
 return {current,load(list,folder,existing){
  const switched=initialized&&home!==normalize(folder);
  if(!initialized||switched){chosen=existing||'';search.value=''}
  rows=list;home=normalize(folder);
  if(chosen&&!rows.some(row=>row.id===chosen))chosen='';
  fill((!initialized||switched)&&!existing);
  initialized=true
 }}
}
function pairExplanation(kind,folder,title,astra){
 const cross=folder.toLowerCase()!==astra.cwd.toLowerCase();
 return [kind+'　'+title,folder,'','Astra　'+astra.title+' · '+astra.id.slice(-6),astra.cwd,
  cross?'\n跨目录配对 · 两端保留各自的工作目录。':''].join('\n').trim()
}
async function opusPair(change=false){
 const original=data.selected,expected=original?.pair;
 dialog(change?'更换会话':'连接 Opus 与 Astra');
 const where=el('select'),left=el('select'),right=el('select');
 for(const [label,input] of [['Opus 项目',where],['Opus · Claude Code',left],['Astra · Codex Desktop',right]]){
  input.setAttribute('aria-label',label);db.append(el('label','',label),input)
 }
 const info=el('p','muted','正在查找会话…');db.append(info);
 actions.append(btn('刷新会话',()=>opusPair(change)));
 const c=await api(change?'opus-replace-options':'opus-choices');
 if(!where.isConnected)return;
 const next=btn('下一步',()=>{
   const opus=c.opus[left.value],astra=picker.current();
   const txt=pairExplanation('Opus',opus.cwd,opus.title+' · '+opus.id.slice(-6),astra);
   confirmAction(change?'确认更换会话':'确认配对',txt+'\n\n'+(change?'原配对将停用，历史记录留在原库。':'')+'允许双方互发消息。Opus 桥启动后将发送一次分工说明。',change?'更换会话':'连接',async()=>{
    const id=await api(change?'opus-replace':'opus-bind',{opus,astra,key:original?.key,expected});await select(id)
   })
 },'btn primary');
 actions.append(next);
 const folders=[...new Set(c.opus.map(x=>x.cwd))];
 for(const f of folders)where.add(new Option(f,f));
 if(change&&folders.includes(original.partnerFolder))where.value=original.partnerFolder;
 if(!folders.length)where.add(new Option('未找到可用项目',''));
 const check=()=>next.disabled=!left.value||!right.value||(change&&c.opus[left.value].id===expected.opus&&picker.current().native_id===expected.astra);
 const picker=astraPicker(right,check);
 function fill(){
  left.replaceChildren();
  c.opus.forEach((row,index)=>{if(row.cwd.toLowerCase()===where.value.toLowerCase())left.add(new Option(row.title+' · '+row.id.slice(-6),String(index)))});
  if(left.length!==1){left.add(new Option(left.length?'请选择会话':'暂无未配对的会话',''),0);left.selectedIndex=0}
  const existing=change&&c.opus.find(row=>row.id===expected.opus&&row.cwd===where.value);
  if(existing)left.value=String(c.opus.indexOf(existing));
  left.onchange=check;
  picker.load(c.astra,where.value,change?c.astra.find(row=>row.native_id===expected.astra)?.id:null);
  info.textContent=c.opus.length&&c.astra.length?'':'缺少会话时，请先在对应客户端发一句话，再刷新列表。'
 }
 where.onchange=fill;fill()
}
async function connectOpus(open){
 const target={key,expected:data.selected.pair};
 note('正在连接 Opus 桥…');
 await api('start-opus',target);
 if(open&&key===target.key)await api('opus',target);
 await refresh(true);note('Opus 桥已连接')
}
async function pick(){
 let path=await api('choose');if(!path)return;
 let known=data.projects.find(p=>p.kind==='neon'&&p.folder.toLowerCase()===path.toLowerCase());
 if(known){
  await select(known.key);
  if(data.selected?.key!==known.key)throw Error('配对已变化，请重新选择项目。');
  return connect(!!data.selected.pair)
 }
 confirmAction('准备项目',path+'\n\n将在 .agents 中配置发信工具，在 .ccbridge 中保存本地消息。分工由工作台统一提供，项目里的 Markdown 文件保持原样。','继续',async()=>{
  const id=await api('prepare',{path});await select(id);setTimeout(()=>run(connect),100)
 })
}
async function connect(additional=false){
 const p=data.selected,expected=additional?null:p.pair,target={key:p.key,expected:p.pair};
 if(additional&&!data.multiNeon)throw Error('请关闭旧协作台窗口，重新打开协作台.cmd 后再添加配对。');
 dialog(additional?'在此目录新建配对':expected?'更换会话':'连接两端');
 db.append(el('p','muted',p.folder));
 if(additional)db.append(el('p','','只列出未配对的会话。现有配对和投递状态保持不变。'));
 const form=el('div'),status=el('p','muted','正在查找会话…');db.append(form,status);
 if(expected){
  const help=el('details'),intro=el('p','', '在 Antigravity 的同一项目里新建空白聊天，选择 Neon，发送下面这句。回来点「刷新会话」，只换上面的 Neon，保留原 Astra。');
  const handoff='请确认项目目录，等我确认配对和本轮任务。暂不读历史材料、不发信、不执行任务。';
  const copy=btn('复制开场白',async()=>{await navigator.clipboard.writeText(handoff);copy.textContent='已复制'});
  help.append(el('summary','','聊天上传太慢？只换 Neon'),intro,el('p','muted',handoff),copy);
  db.append(help)
 }
 const w=wizard={id:key,expected},options=[['neon','Neon · Antigravity'],['astra','Astra · Codex Desktop']];
 let selects={};
 for(const [kind,label] of options){
  let l=el('label','',label),s=el('select');l.htmlFor=s.id=kind+'Choice';selects[kind]=s;form.append(l,s)
 }
 const next=btn('下一步',()=>{
   const astra=picker.current();
   const ids={neon:selects.neon.value,astra:astra.id,astraCwd:astra.cwd};
   const txt=pairExplanation('Neon',p.folder,selects.neon.selectedOptions[0].textContent,astra);
   wizard=null;
   const keepAstra=expected&&ids.astra===expected.astra;
   confirmAction(expected?'确认更换会话':'确认配对',txt+'\n\n'+(keepAstra?'只更换 Neon，保留当前 Astra。旧聊天内容不会自动转入新会话。\n':'')+(expected?'旧消息将保留在历史记录中。暂停状态保持不变。':additional?'新增一组独立配对，保留此目录的其他配对。':'双方可在此项目中互相发送消息。'),expected?'更换会话':'连接',async()=>{
     const id=await api(additional?'add-pair':'bind',{...ids,...target});
     await select(id||p.key);note('已连接')
   });
   actions.firstChild.textContent='上一步';actions.firstChild.onclick=()=>run(()=>connect(additional))
 },'btn primary');next.disabled=true;
 function check(){next.disabled=!(selects.neon.value&&selects.astra.value)||!!(expected&&selects.neon.value===expected.neon&&selects.astra.value===expected.astra)}
 const picker=astraPicker(selects.astra,check);
 let request=0;
 async function load(){
  const serial=++request;
  const c=await api('candidates',{...target,additional});if(serial!==request||wizard!==w||!modal.open||!selects.neon.isConnected)return;
  const missing=[];
  picker.load(c.astra,p.folder,expected?.astra);
  if(!c.astra.length)missing.push('请在 Codex Desktop 新建或打开一条未绑定的聊天。');
  {
   const s=selects.neon,old=s.value||expected?.neon,possible=c.neon.filter(i=>!i.disabled);
   s.replaceChildren(new Option(possible.length?'请选择会话':'尚未找到可用会话',''));
   for(const item of c.neon){
    let o=new Option(item.title+' · '+(item.model?(item.disabled?'请切回 Neon':when(item.stamp))+' · ':'')+item.id.slice(-6),item.id);
    o.disabled=item.disabled;o.title=item.id;s.add(o)
   }
   if(possible.some(i=>i.id===old))s.value=old;else if(!expected&&possible.length===1)s.value=possible[0].id;
   s.onchange=check;
   if(!possible.length)missing.push('在 Antigravity 中打开上面的文件夹，新建聊天，选择 Neon 并发送第一句话。')
  }
  status.textContent=missing.join('\n');check()
 }
 const draft=btn('新建 Astra 草稿',async()=>{
   await api('astra-draft',target);
   w.draft=true;status.textContent='到 Codex Desktop 确认并发送草稿。回来后选择新会话即可。'
 });
 draft.title='在 Codex Desktop 中打开草稿，等待你确认发送';
 actions.append(btn('打开 Antigravity',()=>api('open-app')),draft,btn('刷新会话',()=>{w.draft=false;return load()}),next);
 w.load=async()=>{if(!w.draft||document.hasFocus()){w.draft=false;await load()}};await load()
}
async function pairInfo(){
 const p=data.selected,t=p.pair;
 dialog('会话详情');
 let l=p.partnerTitle,r=p.astraTitle,astraFolder=t.astra_cwd||p.folder;
 if(p.kind==='neon'){
  const c=await api('candidates'),astra=c.astra.find(a=>a.id===t.astra);
  l=c.neon.find(a=>a.id===t.neon)?.title;r=astra?.title;astraFolder=astra?.cwd||astraFolder
 }
 for(const [kind,label,path] of [[p.kind,l,p.partnerFolder||p.folder],['astra',r,astraFolder]]){
  db.append(el('h3','',names[kind]),el('p','',label||'原会话'),el('p','muted',path+'\n'+t[kind]))
 }
 actions.append(btn('完成',close))
}
async function editBrief(){
 const p=data.selected,t=p.pair,target={key:p.key,expected:t};
 const previous=await api('get-brief',target);
 if(key!==target.key)return;
 dialog('本组任务与分工');
 const field=el('textarea'),label=el('label','','补充约定（可选，最多 360 字）');
 label.htmlFor=field.id='pairBrief';field.rows=5;field.maxLength=360;
 field.value=previous||'';
 field.placeholder='例如，Astra 主导调查，搭档独立复核。只交判断，暂不制作。';
 db.append(el('p','',names[p.kind]+' · '+t[p.kind].slice(-6)+' × Astra · '+t.astra.slice(-6)),label,field,
  el('p','muted','仅向这两条会话提供上面的文字。请只填写获准共享的内容。可写工单位置，文件不会随之发送。'),
  el('p','muted','随下次分工更新带入，不唤醒会话。换任一端不继承。清空并保存可撤下补充，已投递的内容仍保留。'));
 actions.append(btn('取消',close),btn('保存本组约定',async()=>{
  await api('set-brief',{...target,previous,text:field.value});
  close();note(field.value.trim()?'已保存本组约定':'已清空本组约定')
 },'btn primary'));
 field.focus()
}
function renamePair(){
 const project=data.selected;
 dialog('给配对起个名字');
 const name=el('input');name.maxLength=48;name.value=project.name.slice(0,48);
 name.placeholder='留空恢复原名';name.setAttribute('aria-label','配对名称');
 db.append(name,el('p','muted','只修改协作台里的显示名称。原聊天和文件夹保持不变。'));
 const save=btn('保存',async()=>{await api('label',{key:project.key,expected:project.pair,label:name.value});close();await refresh()},'btn primary');
 name.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)save.click()};
 actions.append(btn('取消',close),save);name.focus();name.select()
}
function more(){
 const p=data.selected,t=p.pair;
 const items=[['打开项目文件夹','folder',()=>api('folder')],t&&['会话详情','doc',pairInfo],t&&['本组任务与分工','doc',editBrief],['重命名','doc',renamePair]];
 if(p.kind==='opus')items.push(['更换会话','swap',()=>opusPair(true)],
 ['解除配对','close',()=>confirmAction('解除配对？','双方将停止互发消息，历史记录保留在原库。','解除配对',()=>api('disconnect'),true),'danger']);
 else if(t)items.push(['在此目录新建配对','plus',()=>connect(true)],['更换会话','swap',connect],
 [data.autoWake?'关闭 Astra 自动唤醒':'开启 Astra 自动唤醒','astra',async()=>{
  const enabled=!data.autoWake;
  await api('auto-wake',{enabled});await refresh(true);
  note(enabled?'队列滞留时可打开本组 Astra 窗口一次':'已关闭本组自动唤醒，正常投递不变')
 }],[t.active?'暂停投递':'恢复投递',t.active?'pause':'video',async()=>{await api('toggle');await refresh()}],
 ['解除配对','close',()=>confirmAction('解除配对？','将停止这两条会话的协作，保留本地消息与原生聊天。已提交的消息仍可能送达。','解除配对',()=>api('disconnect'),true),'danger']);
 else items.push(['从列表移除','close',()=>confirmAction('移除这个项目？','仅从左侧列表移除，项目文件与历史记录都保留。','移除',()=>api('forget'),true),'danger']);
 pop($('#more'),items)
}
function settings(){
 pop($('#settings'),[['新建配对','plus',newPair],
 ['协作规则','doc',async()=>{
  const shared=await api('rules');
  dialog('协作规则',true);
  db.append(el('p','muted','Neon × Astra 和 Opus × Astra 共用这份规则。各自的默认分工单独保留。可在配对菜单中设置「本组任务与分工」。'),
   el('pre','',shared.trim()),el('p','muted','修改工作台里的「协作规则.md」后，更新会随下一次正常交互带给搭档。'));
  actions.append(btn('打开规则所在文件夹',()=>api('rules-folder')),btn('完成',close,'btn primary'))
 }],
 [document.body.classList.contains('compact')?'舒展行距':'紧凑行距','drawer',()=>{localStorage.compact=document.body.classList.toggle('compact');showFeed()}],
 ['使用帮助','doc',()=>{
 dialog('协作台');db.append(el('p','','点击 Neon 打开 Antigravity，在项目中选择对应的会话。点击 Astra 直接进入配对的 Codex 聊天。请在原生聊天发言。'),
 el('p','','协作记录仅显示双方互发的消息。已提交表示客户端接受，实际处理结果请看回复。文件来自消息中可定位的本地路径。'),
 el('p','','用顶部下拉框查阅旧配对。Ctrl + F 搜索全文、文件名和编号，漏斗可筛选日期和发件人。星号在消息页和文件页分别筛选收藏。'),
 el('p','','在「材料目录」添加本组资料位置或选择工单。右上角的 ··· 管理当前配对。关闭窗口后，投递继续由对应客户端处理。'));actions.append(btn('知道了',close))
 }]])
}

function currentGroup(){
 return data.groups?.[groupId]||Object.values(data.groups||{})[0]
}
function groupLabel(g){
 return g.left.slice(-6)+' × '+g.right.slice(-6)
}
function contextBar(){
 const g=currentGroup(), groups=Object.values(data.groups||{}), selector=$('#group');
 $('#context').hidden=!g;
 if(!g)return;
 selector.replaceChildren(...groups.map((v,i)=>new Option(
  (i===0&&data.selected.pair&&!data.selected.archived?'当前':'历史')+' · '+groupLabel(v)+' · '+v.count+' 封',v.id)));
 selector.value=g.id;selector.title=g.left+'\n'+g.right;selector.disabled=groups.length<2;
 const idx=groups.indexOf(g);
 $('#previous').hidden=groups.length<2;
 $('#previous').textContent=idx?(data.selected.pair?'返回当前':'最近一组'):'上一组';
 $('#launch').hidden=!!idx||!data.selected.pair||!!data.selected.archived;
 $('#more').title=idx?'管理当前配对（不会修改历史记录）':'管理配对';
 $('#previous').onclick=()=>chooseGroup(groups[idx?0:1].id);
 $('#latest').textContent=g.last?'最近往来 '+when(g.last,true):'暂无往来';
 $('#order').title=g.order||'选择本组的工单文档';
 $('#materials').title=g.roots.join('\n');
}
function chooseGroup(id){
 groupId=id;filter='';limit=50;feed.scrollTop=0;$('#unseen').hidden=true;
 contextBar();showFeed()
}
function copyPath(path){
 return btn('复制路径',async()=>{await navigator.clipboard.writeText(path);note('已复制路径')},'btn','copy')
}
function pathError(path,reason){
 dialog('无法打开文件');db.append(el('p','',reason),el('p','muted',path));
 actions.append(copyPath(path),btn('关闭',close))
}
async function saveSetting(act,g,extra={}){
 await api(act,{group:g.id,...extra});await refresh(true)
}
async function showOrder(){
 const g=currentGroup();
 if(!g)return;
 if(!g.order)return materialsPanel();
 try{
  const text=await api('order',{group:g.id});
  dialog('本组工单',true);db.append(el('p','muted',g.order),el('pre','',text));
  actions.append(copyPath(g.order),btn('更换工单',materialsPanel),btn('关闭',close))
 }catch(e){pathError(g.order,e.message)}
}
function materialsPanel(){
 const g=currentGroup();if(!g)return;
 dialog('材料目录与工单');
 db.append(el('p','muted','本组 '+groupLabel(g)+' · 只在下列本地目录定位来信中的文件，不改变模型权限。'));
 for(const path of new Set([...g.roots,...g.extra])){
  const row=el('div','rootRow');row.append(el('span','',path));
  if(g.extra.includes(path))row.append(btn('移除',async()=>{await saveSetting('remove-root',g,{path});materialsPanel()},'btn'));
  db.append(row)
 }
 const change=(act,extra)=>async()=>{await saveSetting(act,g,extra);materialsPanel()};
 db.append(btn('添加材料目录',change('add-root'),'btn','plus'),el('h3','orderHeading','本组工单'),
  el('p','muted',g.order||'选定工单后，可从顶部直接阅读。工单须位于本组材料目录内。'),
  btn(g.order?'选择其他工单':'选择工单',change('set-order'),'btn','doc'));
 if(g.order)db.append(btn('取消关联',change('set-order',{clear:true}),'btn'));
 actions.append(btn('完成',close,'btn primary'))
}
function hasStar(r,file){
 return data.groups[r.group].stars.includes(file?'f:'+file:'m:'+r.id)
}
function starButton(r,file){
 const on=hasStar(r,file),b=mini((on?'取消收藏':'收藏')+(file?'材料':'消息'),'star',async()=>{
  await api('star',{group:r.group,id:r.id,file,on:!on});await refresh(true)
 });
 b.classList.toggle('saved',on);b.setAttribute('aria-pressed',on);return b
}
function fileIcon(s){return /\.(mp4|webm)$/i.test(s)?'video':/\.(jpg|jpeg|gif|webp|png)$/i.test(s)?'photo':'doc'}
async function openFile(r,file){
 try{
  const text=await api('file',{group:r.group,id:r.id,file});
  if(text!==null){
   dialog(file.split('/').pop(),true);db.append(el('p','muted',file),el('pre','',text));
   actions.append(copyPath(file),btn('关闭',close))
  }else if(modal.open)close()
 }catch(e){pathError(file,e.message)}
}
function attachment(r,file,large=false){
 const b=btn('',()=>openFile(r,file),large?'fileRow':'file',fileIcon(file));
 b.title=file;
 if(large){
  const d=el('div','',file.split('/').pop());d.append(el('small','',names[r.sender]+' · '+file));b.append(d,el('time','',when(r.created,true)));
  const row=el('div','material');row.append(b,starButton(r,file),mini('复制材料路径','copy',async()=>{await navigator.clipboard.writeText(file);note('已复制路径')}));
  return row
 }
 b.append(el('span','',file.split('/').pop()));
 return b
}
function unresolved(r,name,info,large=false){
 const candidates=new Map();
 if(!info.paths.length&&!/^(?:\/|[a-z]:|\.\.\/)/i.test(name)){
  const suffix='/'+name.toLowerCase();
  for(const prior of data.items){
   if(prior.group!==r.group||prior.seq>=r.seq)continue;
   for(const path of prior.files){
    if(path.toLowerCase().endsWith(suffix)&&!candidates.has(path))candidates.set(path,prior)
   }
  }
 }
 const b=btn('',()=>{
  dialog(info.paths.length?'核对同名文件':'材料未定位');
  db.append(el('p','',info.reason),el('p','muted',name));
  for(const path of info.paths)db.append(btn(path,()=>openFile(r,path),'fileRow',fileIcon(path)));
  if(candidates.size){
   db.append(el('h3','','本组早先提到的同名材料'),el('p','muted','请核对路径和版本，以下文件来自其他消息。'));
   for(const [path,prior] of candidates)db.append(btn(when(prior.created,true)+' · '+path,()=>openFile(prior,path),'fileRow',fileIcon(path)));
  }
  actions.append(copyPath(name),btn('材料目录',materialsPanel),btn('关闭',close))
 },large?'fileRow missing':'file missing','doc');
 b.title=name+'\n'+info.reason;
 b.append(el('span','',(large?name:name.split('/').pop())+' · '+(info.paths.length?'同名待选':candidates.size?'查看同名材料':'未定位')));
 return b
}
const receipts={queued:'已入队',busy:'排队中 · Astra 忙',stalled:'队列滞留',unconfirmed:'收件未确认',received:'Astra 已收件',taken:'回合内已取件'};
function receiptTime(t){return when(t,true)+':'+String(new Date(t*1000).getSeconds()).padStart(2,'0')}
function receiptInfo(d){
 const lines=[];
 if(d.status==='received')lines.push('原信已进入 Astra 会话。收件时间 '+receiptTime(d.at)+'\n回合编号 '+d.turn);
 else if(d.status==='taken')lines.push('Astra 已在当前回合通过工具取件。');
 else if(d.status==='unconfirmed')lines.push('客户端曾接受入队，但当前无法从队列和会话记录核实收件。请核对原会话，勿直接重发。');
 else lines.push('Desktop 入队时间 '+receiptTime(d.at)+'。'+(d.status==='busy'?'目标正在处理其他输入，等待当前回合结束。':'尚未在目标会话找到这封信。'));
 if(d.duplicate)lines.push('队列仍有相同信件，请核对原会话。');
 if(d.wake)lines.push(when(d.wake.at,true)+(d.wake.result==='failed'?' 自动打开失败，请手动打开 Astra。':' 已请求打开 Astra 一次。'));
 if(['taken','received'].includes(d.status))lines.push('收件不代表任务已完成。');
 return lines.join('\n')
}
function audit(r){
 dialog('投递详情');
 db.append(el('p','',names[r.sender]+'　'+receiptTime(r.created)),el('p','',r.delivery?receipts[r.delivery.status]:states[r.state]||r.state),
   el('p','muted',r.state==='sending'?'正在等待客户端返回。':(r.delivery&&r.note==='Desktop 已入队'?'投递方式　Desktop 原生队列':r.note||'')),el('p','muted','消息编号　'+r.id));
 if(r.delivery)db.append(el('p','',receiptInfo(r.delivery)));
 else if(r.state==='submitted')db.append(el('p','','客户端已接受。是否完成，请核对原会话或后续来信。'));
 actions.append(btn('复制编号',async()=>{await navigator.clipboard.writeText(r.id);close();note('已复制编号')}),btn('关闭',close))
}
function settle(r){
 if(data.selected.kind==='opus'){
  const target={key,expected:data.selected.pair};
  dialog('核对这封信');
  const reason=el('input');reason.placeholder='填写核对结果';reason.maxLength=500;
  db.append(el('p','',r.body.slice(0,180)),el('p','muted','请先在原会话核对实际结果。关闭记录后不会自动重发。'),reason);
  const save=btn('已核对，关闭记录',async()=>{
    await api('settle',{...target,id:r.id,state:r.state,note:reason.value});close();filter='';await refresh()
  },'btn primary');
  save.disabled=true;reason.oninput=()=>save.disabled=!reason.value.trim();
  actions.append(btn('取消',close),save);return
 }
 confirmAction('核对这封信',r.body.slice(0,180)+'\n\n请先查看原会话。确认后只会结束这条异常记录并放行后续投递，不会重发。','已核对，关闭记录',async()=>{
  await api('settle',{id:r.id});filter='';note('已完成核对')
 })
}
function row(r,q){
 let a=el('article'),c=el('div','content'),meta=el('div','meta'),t=el('time','',when(r.created));
 t.title=when(r.created,true);meta.append(el('strong','',names[r.sender]),t);
 if(r.old)meta.append(el('span','tag old','旧配对'));
 if(r.delivery){
  const tag=btn(receipts[r.delivery.status],()=>audit(r),'tag receipt '+r.delivery.status);
  tag.title=receiptInfo(r.delivery);meta.append(tag)
 }
 if(problem(r)||['sending','queued','cancelled','closed','awaiting_reply'].includes(r.state))meta.append(el('span','tag',problem(r)?'待核对':states[r.state]));
 meta.append(starButton(r),mini('消息操作','more',anchor=>pop(anchor,[
 ['复制正文','copy',async()=>{await navigator.clipboard.writeText(r.body);note('已复制正文')}],
 ['投递详情','doc',()=>audit(r)],!r.old&&!data.selected.archived&&problem(r)&&['处理异常','check',()=>settle(r)]
 ])));
 a.append(avatar(r.sender),c);c.append(meta);
 let body=el('div','body');c.append(body);
 if(q){
  const index=r.body.toLowerCase().indexOf(q);
  if(index!==-1)body.append(r.body.slice(0,index),el('mark','',r.body.slice(index,index+q.length)),r.body.slice(index+q.length));
  else body.textContent=r.body
 }else{
  body.textContent=r.body;
  if(!expanded.has(r.id))body.classList.add('clamped');
 }
 if(r.reply)c.append(el('div','reply',r.reply));
 if(r.files.length||Object.keys(r.missing).length){
  const chips=el('div','chips'),first=r.files.slice(0,3);
  first.forEach(f=>chips.append(attachment(r,f)));
  if(r.files.length>3){
   const rest=btn('+'+(r.files.length-3)+' 个文件',()=>{rest.remove();r.files.slice(3).forEach(f=>chips.append(attachment(r,f)))},'file');
   chips.append(rest)
  }
  const missing=Object.entries(r.missing);
  if(missing.length)chips.append(btn(missing.length+' 条路径待核对',()=>{
   dialog('核对材料路径');for(const [path,info] of missing)db.append(unresolved(r,path,info,true));
   actions.append(btn('完成',close))
  },'expand'));
  c.append(chips)
 }
 if(!r.old&&!data.selected.archived&&problem(r))c.append(btn('核对这封信',()=>settle(r),'btn'));
 feed.append(a);
 if(!q&&(expanded.has(r.id)||body.scrollHeight>body.clientHeight+2)){
  const toggle=btn('',()=>{
   const small=body.classList.toggle('clamped');
   if(small)expanded.delete(r.id);else expanded.add(r.id);
   title();if(small&&a.getBoundingClientRect().top<feed.getBoundingClientRect().top)a.scrollIntoView({block:'start'})
  },'expand');
  function title(){toggle.textContent=expanded.has(r.id)?'收起':'展开全文';toggle.setAttribute('aria-expanded',expanded.has(r.id));if(!expanded.has(r.id))toggle.append(icon('down'))}
  title();body.after(toggle)
 }
}
function empty(title,desc,ic='doc',button){
 let box=el('div','empty');box.append(icon(ic),el('h3','',title),el('p','',desc));if(button)box.append(button);feed.append(box)
}
function dateKey(t){
 const d=new Date(t*1000);
 return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')
}
function chooseDates(){
 dialog('按日期筛选');
 const from=el('input'),to=el('input');
 for(const [label,input,value] of [['起始日期',from,startDate],['结束日期',to,endDate]]){
  input.type='date';input.value=value;input.setAttribute('aria-label',label);db.append(el('label','',label),input)
 }
 actions.append(btn('取消',close),btn('应用',()=>{
  if(from.value&&to.value&&from.value>to.value)throw Error('结束日期不能早于起始日期');
  startDate=from.value;endDate=to.value;close();limit=50;feed.scrollTop=0;showFeed()
 },'btn primary'))
}
function showFeed(){
 const p=data.selected;if(!p)return;
 const q=$('#find').value.trim().toLowerCase(),files=view==='files',g=currentGroup();
 $('#stream').classList.toggle('on',!files);$('#files').classList.toggle('on',files);
 $('#find').placeholder=files?'搜索文件':'搜索消息';$('#find').setAttribute('aria-label',$('#find').placeholder);
 $('#filter').classList.toggle('on',!!(filter||startDate||endDate));
 $('#starred').classList.toggle('saved',starred);$('#starred').setAttribute('aria-pressed',starred);
 feed.replaceChildren();
 if(data.error){empty('暂时无法打开',data.error,'folder',btn('重试',()=>refresh(true)));return}
 if(!p.pair&&!filter&&!q)empty('连接两条会话','在 Antigravity 打开本项目，Astra 可以选择其他目录的已有聊天。','swap',btn('选择会话',connect,'btn primary'));
 const matches=data.items.filter(r=>{
  if(r.group!==g?.id)return false;
  if(startDate&&dateKey(r.created)<startDate||endDate&&dateKey(r.created)>endDate)return false;
  if(filter==='issue')return problem(r);
  return !filter||r.sender===filter
 });
 function chip(label,clear){feed.append(btn(label+'　×',()=>{clear();showFeed()},'expand criterion'))}
 if(filter)chip(names[filter]||'待核对',()=>filter='');
 if(startDate||endDate)chip((startDate||'最早')+' 至 '+(endDate||'今天'),()=>startDate=endDate='');
 if(starred)chip(files?'已收藏材料':'已收藏消息',()=>starred=false);
 if(q)chip('清除搜索',()=>$('#find').value='');
 let n=0,seen=new Set(),unavailable=new Map();
 for(const r of matches){
  if(files){
   for(const f of r.files){
    if(seen.has(f)||!f.toLowerCase().includes(q)||starred&&!hasStar(r,f))continue;
    seen.add(f);if(++n<=limit)feed.append(attachment(r,f,true))
   }
   if(!starred)for(const [path,info] of Object.entries(r.missing)){
    if(path.toLowerCase().includes(q)&&!unavailable.has(path))unavailable.set(path,[r,info])
   }
  }else if((!starred||hasStar(r))&&(!q||[r.body,r.id,r.reply||'',...r.files].some(s=>s.toLowerCase().includes(q)))){
   if(++n<=limit)row(r,q)
  }
 }
 if(unavailable.size&&n<=limit){
  const wrap=el('details','unavailable');wrap.open=!n||!!q;
  wrap.append(el('summary','',unavailable.size+' 条路径待核对'));
  for(const [path,[r,info]] of unavailable)wrap.append(unresolved(r,path,info,true));
  feed.append(wrap)
 }
 if(!n&&!unavailable.size&&(p.pair||filter||q)){
  if(filter||q||starred||startDate||endDate)empty('没有找到匹配项','换个关键词，或取消筛选。','search');
  else if(files)empty('暂无可打开的文件','这里收集消息中带有项目路径的图片、视频和文档。','folder');
  else empty('暂无往来记录','有消息时会显示在这里。','swap')
 }
 if(n>limit)feed.append(btn('加载更早的记录（剩余 '+(n-limit)+'）',()=>{let y=feed.scrollTop;limit+=50;showFeed();feed.scrollTop=y},'btn'))
}
function alerts(){
 const box=$('#alerts'),p=data.selected,ns=data.items.filter(r=>!r.old&&problem(r));box.replaceChildren();
 if(p.archived)return;
 function add(text,label,fn){
  const line=el('div','notice',text);
  if(fn)line.append(btn(label,fn,''));box.append(line)
 }
 if(ns.length)add(ns.length+' 封消息待核对','查看',()=>{groupId='';contextBar();setTab('stream','issue')});
 const delayed=data.items.filter(r=>!r.old&&r.delivery?.status==='stalled');
 if(delayed.length&&p.pair?.active){
  const wake=delayed[delayed.length-1].delivery.wake;
  const why=wake?(wake.result==='failed'?'自动打开失败':'已请求打开一次，尚未收件'):
   data.autoWake?'满足条件时会尝试打开会话一次':'本组自动唤醒已关闭';
  add(delayed.length+' 封 Neon 来信仍在 Desktop 队列。'+why+'。','打开 Astra',()=>api('astra'))
 }
 if(p.pair&&!p.pair.active)add('此配对已暂停','恢复投递',async()=>{await api('toggle');await refresh()});
 else if(data.conflict)add(data.conflict);
 else if(!data.online)add(p.kind==='opus'?'Opus 桥离线，可查看历史记录。':'Neon 桥离线，投递需要 Antigravity 保持运行。',p.kind==='opus'?'连接服务':'打开应用',p.kind==='opus'?()=>connectOpus(false):()=>api('open-app'))
}
function launch(){
 const p=data.selected,l=$('#launch');l.replaceChildren();l.hidden=!p.pair||!!p.archived;
 if(l.hidden)return;
 for(const k of [p.kind,'astra']){
  const title={neon:'Antigravity',astra:'Codex Desktop',opus:data.online?'Claude Code':'连接并打开'}[k];
  let b=btn('',async()=>{
   if(k==='opus'&&!data.online)return connectOpus(true);
   await api(k==='neon'?'open-app':k);
   if(k==='neon')note('已请求打开 Antigravity，请在项目里选择原聊天')
  },k,k);b.append(el('strong','',names[k]),el('span','',title),icon('arrow'));
  b.title=k==='neon'?'打开 Antigravity 应用，在项目中继续原聊天':title;l.append(b)
 }
}
function render(){
 const p=data.selected,sidebar=$('#pairs');sidebar.replaceChildren();
 const archive=el('details','archive'),histories=data.projects.filter(x=>x.archived);
 archive.append(el('summary','','Opus 历史配对 · '+histories.length));
 archive.open=!!p?.archived||!!sidebar.dataset.archive;
 archive.ontoggle=()=>{sidebar.dataset.archive=archive.open?'1':''};
 for(const project of data.projects){
  const b=btn('',()=>select(project.key),'pair'+(project.key===key?' selected':''));
  b.title=project.name+'\n'+project.folder;
  let d=el('div'),text=names[project.kind]+' × Astra';
  if(project.kind==='neon'&&project.pair){
   const ids=project.pair.neon.slice(-6)+' × '+project.pair.astra.slice(-6);
   b.title+='\nNeon × Astra　'+ids;
   if(data.projects.some(other=>other.key!==project.key&&other.kind==='neon'&&other.folder===project.folder))
    text=project.pair.active?'Neon '+ids:ids
  }
  if(!project.pair)text='等待连接';else if(!project.pair.active)text+=' · 已暂停';
  if(project.archived)text=project.pair.opus.slice(-6)+' × '+project.pair.astra.slice(-6);
  d.append(el('strong','',project.name),el('small','',text));b.append(avatar(project.kind),d);(project.archived?archive:sidebar).append(b)
 }
 if(histories.length)sidebar.append(archive);
 $('#health').classList.toggle('ok',!!data.online);$('#health span').textContent=!p?'连接状态':data.online?'桥接在线':'桥接离线';
 $('header').hidden=!p;$('#welcome').hidden=!!p;feed.hidden=!p;
 if(!p){
  const logo=el('img');logo.src='/logo.svg';
  $('#welcome').replaceChildren(logo,el('h1','','连接两条聊天'),el('p','','在原来的应用里和搭档交谈，在这里看双方的往来与文件。'),btn('新建配对',newPair,'btn primary','plus'));
  return
 }
 $('header h1').textContent=p.name;$('header h1').title=p.name;$('#folder').title=p.folder;
 $('#more').hidden=$('#folder').hidden=!!p.archived;
 launch();contextBar();alerts();showFeed()
}
function reset(){
 groupId=startDate=endDate='';starred=false;view='stream';filter='';expanded.clear();limit=50;$('#find').value='';feed.scrollTop=0;$('#unseen').hidden=true
}
function setTab(v,by=''){
 if(view===v||by){groupId=startDate=endDate='';starred=false;filter=by;contextBar()}
 view=v;limit=50;feed.scrollTop=0;$('#find').value='';showFeed();$('#unseen').hidden=true
}
async function select(id){
 drawer(false);key=id;reset();await refresh(true);
 if(data.selected?.key===id)await api('remember')
}
async function refresh(force=false){
 const last=++generation;
 const result=await api('snapshot',{version:force?null:data.version});if(last!==generation||result.unchanged)return;
 if(!force&&JSON.stringify({...data,version:null})===JSON.stringify({...result,version:null})){data.version=result.version;return}
 const current=result.selected?.key||'';
 const switched=current!==data.selected?.key||JSON.stringify(result.selected?.pair)!==JSON.stringify(data.selected?.pair)||result.selected?.archived!==data.selected?.archived;
 if(switched)reset();
 const y=feed.scrollTop, before=feed.scrollHeight, isNew=!switched&&data.items?.[0]?.id!==result.items[0]?.id;
 data=result;key=current;
 if(key)localStorage.lastPair=key;
 render();
 if(!switched&&y>30){feed.scrollTop=y+(isNew?feed.scrollHeight-before:0);if(isNew)$('#unseen').hidden=false}
}
function add(id,ic,fn){const n=$('#'+id);n.prepend(icon(ic));n.onclick=()=>run(fn)}
add('new','plus',newPair);add('more','more',more);add('cross','close',close);add('drawer','drawer',()=>drawer(true));add('settings','gear',settings);add('folder','folder',()=>api('folder'));add('files','folder',()=>setTab('files'));
$('#group').onchange=()=>chooseGroup($('#group').value);
add('order','doc',showOrder);add('materials','folder',materialsPanel);
add('starred','star',()=>{starred=!starred;limit=50;feed.scrollTop=0;showFeed()});
add('filter','filter',()=>{
 const choices=[['','全部'],[data.selected.kind,names[data.selected.kind]],['astra','Astra']];
 if(data.items.some(r=>!r.old&&problem(r)))choices.push(['issue','待核对']);
 const options=choices.map(([v,t])=>[t,filter===v?'check':'',()=>{filter=v;limit=50;feed.scrollTop=0;showFeed()},filter===v?'on':'']);
 options.push(['按日期筛选','filter',chooseDates]);
 const old=data.items.find(r=>r.old);
 if(old)options.push(['旧配对记录','swap',()=>chooseGroup(old.group)]);
 pop($('#filter'),options)
});
$('#stream').onclick=()=>setTab('stream');$('#overlay').onclick=()=>drawer(false);
$('#unseen').onclick=()=>{feed.scrollTop=0;$('#unseen').hidden=true};
$('#health').onclick=()=>{dialog('连接状态');db.append(el('p','',data.selected?names[data.selected.kind]+' 投递服务'+(data.online?'在线':'离线'):'尚未选择配对'),el('p','muted','在线表示后台服务正常。每封信的投递详情可在消息旁的 ··· 查看。'));actions.append(btn('完成',close))};
$('.search').prepend(icon('search'));$('#find').oninput=()=>{limit=50;feed.scrollTop=0;showFeed()};
document.body.classList.toggle('compact',localStorage.compact==='true');
let resizeTimer;window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(innerWidth>815)drawer(false);const y=feed.scrollTop;showFeed();feed.scrollTop=y},160)});
async function poll(){
 if(pending)return;pending=true;
 try{
  await refresh();
  if(wizard&&modal.open&&wizard.id===key&&$('#neonChoice')&&!$('#dialogbody select:focus'))await wizard.load()
 }catch(e){$('#health span').textContent='连接失败';$('#health').classList.remove('ok');note('工作台未连接，请重新打开。'+e.message)}
 finally{pending=false}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
window.addEventListener('pagehide',event=>{
 if(!event.persisted)fetch('/api',{method:'POST',keepalive:true,headers:{Authorization:token},
  body:JSON.stringify({act:'window-closed'})}).catch(()=>{});
});
poll();setInterval(()=>{if(!document.hidden)poll()},3500);
setInterval(()=>{if(document.hidden)api('ping').catch(()=>{})},45000);
