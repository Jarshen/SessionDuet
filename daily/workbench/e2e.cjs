const path=require('path'),fs=require('fs'),assert=require('node:assert/strict');
const pw=require(process.env.PLAYWRIGHT_PATH||path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const {spawn}=require('child_process');
const evidence=process.env.SESSIONDUET_EVIDENCE||path.resolve(__dirname,'../data/neon/协作台改版/收件与唤醒验收');
fs.mkdirSync(evidence,{recursive:true});
async function test(b,live){
 const proc=spawn('python.exe',['-B','-X','utf8',path.join(__dirname,'qa_host.py'),...(live?['--readonly']:[])],{windowsHide:true,stdio:['pipe','pipe','inherit']});
 const page=await b.newPage({viewport:{width:1180,height:820}});
 const url=await new Promise((res,rej)=>{proc.stdout.once('data',s=>res(String(s).trim()));proc.once('exit',()=>rej(Error('fixture stopped')))});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const el=s=>page.locator(s),click=s=>el(s).first().click(),button=s=>page.getByRole('button',{name:s,exact:true}).first().click();
 const shot=name=>page.screenshot({path:path.join(evidence,name+'.png')});
 const ask=act=>page.evaluate(act=>api(act),act);
 const reload=()=>page.evaluate(()=>refresh(true));
 const auto=async()=>{await click('#more');await button('更换会话');await el('#neonChoice option').nth(2).waitFor({state:'attached'});await el('#neonChoice').selectOption({index:2});await el('#astraChoice').selectOption({index:2});await button('下一步');await click('#actions button:last-child')};
 page.setDefaultTimeout(5000);
 try{
  await page.goto(url);
  if(live){
   await page.waitForFunction(()=>Array.isArray(data.projects));
   if(!await el('.pair').count()){
    await el('#welcome button').waitFor();assert.deepEqual(errors,[]);return
   }
   if(await el('.pair .neon').count()){
    await click('.pair .neon');
    await page.waitForFunction(()=>data.selected?.kind==='neon'&&document.querySelector('.pair .neon').closest('.pair').classList.contains('selected'));
   }
   assert.equal(await page.evaluate(()=>data.error),undefined);
   await click('#settings');await shot('新版设置');
   assert.equal(await el('#menu').getByText('Opus 工作台').count(),0);
   await page.keyboard.press('Escape');
   await shot('实际首页');
   const incident=await page.evaluate(()=>data.projects.find(p=>p.kind==='neon'&&p.key!==key&&p.pair)?.key);
   if(incident){
    const original=await page.evaluate(()=>key);
    await page.evaluate(id=>select(id),incident);
    const tag=el('article .receipt.received');
    if(await tag.count()){await tag.first().click();await shot('收件核对');await click('#cross')}
    await page.evaluate(id=>select(id),original)
   }
   console.log('live',await el('.pair').count(),await el('article').count(),'messages',await el('article .file').count(),'file chips');
   await click('#files');await shot('实际文件');
   await click('#stream');
   if(await el('article .expand').count()){await click('article .expand');await shot('展开长信')}
   if(await el('#previous').isVisible()){
    await click('#previous');await click('#files');await shot('历史材料');await click('#stream');await click('#previous');
   }
   if(await el('.pair .opus:visible').count()){
    await click('.pair .opus');await page.waitForFunction(()=>data.selected?.kind==='opus');await shot('Opus');
    if(await el('.pair .neon').count()){await click('.pair .neon');await page.waitForFunction(()=>data.selected?.kind==='neon')}
   }
   await page.setViewportSize({width:760,height:590});await page.waitForTimeout(240);await shot('窄窗口');
   await click('#drawer');await el('aside').waitFor();
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   assert.deepEqual(errors,[]);return
  }
  await el('#welcome button').waitFor();await shot('首次使用');
  await click('#settings');await button('协作规则');
  await el('#dialogbody pre').waitFor();
  assert.equal(await el('#dialogbody pre').innerText(),fs.readFileSync(path.join(__dirname,'../协作规则.md'),'utf8').replaceAll('\r\n','\n').trim());
  await shot('协作规则');await button('完成');
  assert.equal((await page.request.post(url.split('#')[0]+'api',{data:{act:'snapshot'}})).status(),403);
  await click('#welcome button');await shot('选择搭档');await click('#dialogbody .option');
  await el('#dialogbody').getByText(/分工由工作台统一提供/).waitFor();
  await button('继续');await el('#neonChoice').waitFor();await page.getByText('在 Antigravity 中打开上面的文件夹',{exact:false}).waitFor();await shot('等待连接');
  assert.deepEqual(await ask('project-files'),['.agents','.ccbridge']);
  await button('新建 Astra 草稿');
  const draft=new URL((await ask('ops'))[0]);
  assert.ok(!draft.searchParams.get('prompt').includes('.md'));
  assert.ok(draft.searchParams.get('prompt').includes('首封来信'));
  assert.ok(draft.href.length<1800);
  console.log('PASS shared rules, no project MD, draft link length',draft.href.length);
  assert.equal(draft.protocol,'codex:');assert.equal(draft.pathname,'/new');assert(draft.searchParams.get('path').endsWith('示例 项目'));assert(draft.searchParams.get('prompt').includes('暂不发信'));
  await ask('seed');await button('刷新会话');await el('#neonChoice option').nth(2).waitFor({state:'attached'});
  await el('#neonChoice').selectOption({index:1});await el('#astraChoice').selectOption({index:1});await button('下一步');await button('连接');
  await el('#launch button').first().waitFor();await click('#launch .neon');await click('#launch .astra');
  assert.deepEqual((await ask('ops')).slice(1),['neon','codex://threads/00000000-0000-0000-0000-00000000000a']);
  const brief=async()=>{
   await click('#more');await button('本组任务与分工');await el('#pairBrief').waitFor();
   return el('#pairBrief').inputValue()
  };
  assert.equal(await brief(),'');
  await el('#pairBrief').fill('Astra 主持，先独立看原件');await button('保存本组约定');
  await el('#pairBrief').waitFor({state:'hidden'});
  assert.equal(await brief(),'Astra 主持，先独立看原件');await shot('本组分工');await button('取消');
  console.log('PASS onboarding and correct open targets');
  await ask('messages');await reload();await el('article .expand').first().waitFor();await shot('异常提示');
  assert.equal(await page.evaluate(async()=>{
   const current=await api('snapshot');
   return (await api('snapshot',{version:current.version})).unchanged
  }),true);
  await click('article .expand');assert.equal(await el('article:first-child .body').first().evaluate(e=>e.classList.contains('clamped')),false);
  await el('#find').fill('关键词末尾');assert.equal(await el('article').count(),1);assert.equal(await el('mark').count(),1);
  await click('#files');await click('.fileRow');await el('pre').waitFor();assert.match(await el('pre').innerText(),/<script>/);await click('#cross');
  assert.equal(await el('header h1').innerText(),'示例 项目');
  await click('.material [aria-label="收藏材料"]');await el('.material .saved').first().waitFor();
  await click('#starred');assert.equal(await el('.material').count(),1);await click('#starred');
  await click('#materials');await button('添加材料目录');await el('.rootRow').filter({hasText:'参考资料'}).waitFor();
  await button('选择工单');await button('取消关联').then(()=>el('#dialogbody').getByText(/选定工单后/).waitFor());
  await button('选择工单');await el('#dialogbody').getByText(/demo.md/).waitFor();await button('完成');
  await click('#order');await el('pre').waitFor();await click('#cross');
  await click('.unavailable summary');await el('.unavailable .missing').filter({hasText:'同名待选'}).first().click();
  await el('#actions').getByText('复制路径').waitFor();assert.equal(await el('#dialogbody .fileRow').count(),2);
  await el('#dialogbody .fileRow').filter({hasText:'参考资料'}).click();assert.equal(await el('pre').innerText(),'另一个版本');
  await click('#cross');await el('.unavailable .missing').filter({hasText:'查看同名材料'}).click();
  await el('#dialogbody .fileRow').filter({hasText:'original.md'}).click();assert.equal(await el('pre').innerText(),'早先材料');
  await click('#cross');await click('#stream');await click('article [aria-label="收藏消息"]');
  await el('article .saved').waitFor();await page.reload();await el('article .saved').waitFor();
  await click('#starred');assert.equal(await el('article').count(),1);await click('#starred');
  await click('#filter');await button('按日期筛选');await el('input[type=date]').last().fill('2001-01-01');await button('应用');
  assert.equal(await el('article').count(),0);await click('.criterion');await el('article').first().waitFor();
  console.log('PASS material roots, work order, date range, saved messages and files');
  await click('#stream');await click('#filter');await button('Astra');assert.equal(await el('article .neon').count(),0);
  await click('#stream');await click('#more');await button('暂停投递');await el('#alerts').getByText('恢复投递').click();
  await page.waitForFunction(()=>data.selected.pair.active);
  const firstPair=await page.evaluate(()=>data.selected);
  await click('#new');await click('#dialogbody .neon');
  await page.waitForFunction(()=>document.querySelector('#neonChoice')?.value.endsWith('2'));
  assert.match(await el('#dialogtitle').innerText(),/在此目录新建配对/);
  assert.equal(await el('#neonChoice option').count(),2);
  assert.equal(await el('#astraChoice optgroup option').count(),3);
  assert.ok(await el('#astraChoice').inputValue().then(v=>v.endsWith('b')));
  await button('下一步');await button('上一步');
  await page.waitForFunction(()=>document.querySelector('#neonChoice')?.value.endsWith('2'));
  await shot('同目录新增');
  await button('下一步');await button('连接');
  await page.waitForFunction(()=>data.projects.length===2&&data.selected.pair?.neon.endsWith('2'));
  assert.equal(await page.evaluate(()=>data.items.length),0);
  assert.equal(await el('#alerts .notice').count(),0);
  await click('#more');await button('重命名');await el('#dialogbody input').fill('独立研究组');await button('保存');
  await page.waitForFunction(()=>data.selected.name==='独立研究组');
  await click('#more');await button('暂停投递');await page.waitForFunction(()=>!data.selected.pair.active);
  await page.reload();await el('#launch .neon').waitFor();
  assert.equal(await el('header h1').innerText(),'独立研究组');
  await el('.pair').filter({hasText:firstPair.name}).first().click();
  await page.waitForFunction(k=>data.selected.key===k,firstPair.key);
  assert.deepEqual(await page.evaluate(()=>data.selected.pair),firstPair.pair);
  assert.equal(await page.evaluate(()=>data.items.length),207);
  assert.ok(await el('.pair.selected small').evaluate(e=>e.innerText.includes('00000a')&&e.scrollWidth<=e.clientWidth));
  await shot('同目录两组配对');
  await click('#more');await button('在此目录新建配对');
  await el('#dialogbody').getByText(/新建聊天，选择 Neon/).waitFor();
  assert.equal(await el('#neonChoice option').count(),1);
  await click('#cross');await click('#more');await button('更换会话');
  await page.waitForFunction(()=>document.querySelector('#neonChoice')?.value.endsWith('1'));
  assert.equal(await el('#neonChoice option').count(),2);
  assert.equal(await el('#astraChoice optgroup option').count(),3);
  await click('#cross');await el('.pair').filter({hasText:'独立研究组'}).click();
  await page.waitForFunction(()=>data.selected.name==='独立研究组');
  await click('#more');await button('解除配对');await click('#actions button:last-child');
  await page.waitForFunction(()=>!data.selected.pair);
  await click('#more');await button('从列表移除');await click('#actions button:last-child');
  await page.waitForFunction(k=>data.projects.length===1&&data.selected.key===k,firstPair.key);
  assert.deepEqual(await page.evaluate(()=>data.selected.pair),firstPair.pair);
  console.log('PASS independent pairs in one Neon folder, busy endpoints, labels, pause, reload, removal');
  await auto();await el('.problem').waitFor();assert.match(await el('.problem').innerText(),/未决/);await click('#cross');
  await button('查看');await button('核对这封信');await button('已核对，关闭记录');
  await page.waitForFunction(()=>data.items.every(x=>x.state!=='unknown'));
  console.log('PASS search, file, long text, filter, pause, rebind blocked by 207th message, resolve');
  await auto();await page.waitForFunction(()=>data.selected.pair.astra.endsWith('b'));
  assert.equal(await el('#group option').count(),2);assert.equal(await el('#order').getAttribute('title'),'选择本组的工单文档');
  await click('#previous');await el('article .saved').waitFor();await shot('分组历史');
  assert.match(await el('#order').getAttribute('title'),/demo.md/);await click('#previous');
  assert.equal(await el('article').count(),0);await click('#filter');await button('旧配对记录');assert.equal(await el('article').count(),50);
  await click('#stream');await ask('incoming');await page.getByText('新到消息',{exact:true}).waitFor();
  await ask('delivered');await reload();await page.reload();await page.getByText('新到消息',{exact:true}).waitFor();
  await el('.receipt.stalled').waitFor();await shot('滞留提醒');
  await click('#more');await button('关闭 Astra 自动唤醒');await el('#alerts').getByText(/已关闭/).waitFor();
  await click('#more');await button('开启 Astra 自动唤醒');await page.waitForFunction(()=>data.autoWake);
  await ask('consumed');await reload();await click('.receipt.received');
  await el('#dialogbody').getByText(/test-turn/).waitFor();await click('#cross');
  assert.equal(await el('.receipt.stalled').count(),0);
  console.log('PASS native queue delay, wake switch, confirmed receipt and turn ID');
  const before=await page.evaluate(()=>data.selected.pair);
  await click('#more');await button('更换会话');await click('#dialogbody summary');
  assert.match(await el('#dialogbody details').innerText(),/暂不读历史材料.*不发信.*不执行任务/);
  await el('#neonChoice').selectOption({index:1});
  await button('刷新会话');await button('下一步');
  assert.match(await el('#dialogbody').innerText(),/只更换 Neon，保留当前 Astra/);
  await click('#actions button:last-child');
  await page.waitForFunction(old=>data.selected.pair.neon!==old.neon,before);
  assert.equal(await page.evaluate(()=>data.selected.pair.astra),before.astra);
  await click('#filter');await button('旧配对记录');await page.getByText('新到消息',{exact:true}).waitFor();
  console.log('PASS replacing Neon alone keeps Astra and old mail');
  await click('#more');await button('解除配对');await click('#actions button:last-child');await button('选择会话');
  console.log('PASS safe replacement, history, live arrival, reload, disconnect');
  const search=page.getByRole('searchbox',{name:'搜索 Astra 会话'});
  await el('#neonChoice option').nth(2).waitFor({state:'attached'});
  await el('#neonChoice').selectOption({index:1});
  await search.fill('pIpElInE');
  assert.equal(await el('#astraChoice optgroup option').count(),1);
  assert.equal(await el('#astraChoice').inputValue(),'');
  assert.ok(await page.getByRole('button',{name:'下一步'}).isDisabled());
  await el('#astraChoice').selectOption({index:1});
  await button('刷新会话');await el('.astraPath').getByText(/分析平台$/).waitFor();
  await shot('跨目录选择');
  await button('下一步');
  assert.match(await el('#dialogbody').innerText(),/示例 项目[\s\S]*研究 Pipeline[\s\S]*分析平台[\s\S]*跨目录配对/);
  await shot('跨目录确认');await button('连接');
  await page.waitForFunction(()=>data.selected.pair?.astra.endsWith('c'));
  assert.ok(await page.evaluate(()=>data.selected.pair.astra_cwd.endsWith('分析平台')&&data.selected.folder.endsWith('示例 项目')));
  await click('#more');await button('更换会话');
  await page.waitForFunction(()=>document.querySelector('#astraChoice')?.value.endsWith('c'));
  await search.fill('00000d');assert.equal(await el('#astraChoice optgroup option').count(),1);
  await search.fill('另一项目');await el('#astraChoice').selectOption({index:1});
  await button('下一步');await click('#actions button:last-child');
  await page.waitForFunction(()=>data.selected.pair.astra.endsWith('d'));
  await page.reload();await el('#launch .neon').waitFor();
  await click('#more');await button('会话详情');await el('#dialogbody').getByText(/另一项目/).waitFor();
  await button('完成');assert.deepEqual(await ask('remote-files'),[]);
  await click('#more');await button('解除配对');await click('#actions button:last-child');await button('选择会话');
  console.log('PASS Neon cross-directory, search, confirmation, replacement and project isolation');
  await click('#cross');await click('#new');await click('#dialogbody .opus');await button('下一步');await button('连接');
  await el('#launch .opus').waitFor();
  await click('#more');await button('重命名');await el('#dialogbody input').fill('小窗试验');await button('保存');
  await page.waitForFunction(()=>document.querySelector('h1').textContent==='小窗试验');
  await page.evaluate(()=>localStorage.clear());await page.reload();await el('#launch .opus').waitFor();
  assert.equal(await el('header h1').innerText(),'小窗试验');
  assert.equal(await brief(),'');await button('取消');
  console.log('PASS Opus pair creation, local nickname and reopen without browser storage');
  assert.equal(await page.evaluate(()=>document.body.innerText.includes('Opus 工作台')),false);
  await click('#settings');assert.equal(await el('#menu').getByText('Opus 工作台').count(),0);
  await page.keyboard.press('Escape');await click('#launch .opus');
  await page.waitForFunction(()=>data.online);
  assert.deepEqual((await ask('ops')).slice(-2),['bridge-only','http://127.0.0.1:3001/session/00000000-0000-0000-0000-000000000064']);
  await ask('opus-issue');await reload();await button('核对这封信');
  await el('#dialogbody input').fill('测试核对');await click('#actions button:last-child');
  await page.waitForFunction(()=>data.items[0]?.state==='cancelled');
  await click('#more');await button('更换会话');await el('#dialogbody select').nth(1).selectOption({value:'1'});
  await search.fill('另一项目');await el('#dialogbody select').nth(2).selectOption({index:1});
  await shot('Opus跨目录选择');
  await button('下一步');assert.match(await el('#dialogbody').innerText(),/示例 项目[\s\S]*另一项目[\s\S]*跨目录配对/);
  await click('#actions button:last-child');
  await page.waitForFunction(()=>data.selected.pair.opus.endsWith('66'));
  assert.ok(await page.evaluate(()=>data.selected.pair.astra.endsWith('68')&&data.selected.folder.endsWith('另一项目')));
  await click('#more');await button('更换会话');
  await page.waitForFunction(()=>document.querySelector('#dialogbody select:last-of-type')?.value.endsWith('68'));
  assert.equal(await el('#dialogbody select').nth(1).inputValue(),'1');
  await click('#cross');
  await click('#more');await button('解除配对');await click('#actions button:last-child');
  await page.waitForFunction(()=>data.selected.kind==='neon');
  await click('.archive summary');await click('.archive button');await page.waitForFunction(()=>data.selected.archived);
  await el('article').first().waitFor();assert.equal(await el('#launch').isVisible(),false);assert.equal(await el('#more').isVisible(),false);
  console.log('PASS no legacy panel, Opus service-only, reconcile, replace and disconnect');
  assert.deepEqual(errors,[]);
 }catch(e){console.error('FAIL',errors, (await el('body').innerText()).slice(0,190));await shot('错误');throw e}
 finally{
  const done=new Promise(resolve=>proc.once('exit',resolve));
  proc.stdin.end();await page.close();
  assert.equal(await done,0,'fixture failed during shutdown')
 }
}
async function testClose(browser){
 const child=spawn('python.exe',['-B','-X','utf8',path.join(__dirname,'qa_host.py'),'--window-test'],{windowsHide:true});
 const exited=new Promise(resolve=>child.once('exit',resolve));
 const timer=setTimeout(()=>child.kill(),24000);
 try{
  const url=await Promise.race([new Promise(resolve=>child.stdout.once('data',chunk=>resolve(String(chunk).trim()))),exited]);
  const page=await browser.newPage();
  await page.goto(url);
  await page.locator('#welcome button').waitFor({timeout:4000});
  await page.reload();
  await page.locator('#welcome button').waitFor({timeout:4000});
  const started=Date.now();
  await page.close({runBeforeUnload:true});
  assert.equal(await exited,0);
  const delay=Date.now()-started;
  assert(delay<14000);
  console.log('PASS window reload and close, UI server retired in '+delay+' ms');
 }finally{clearTimeout(timer);if(child.exitCode===null)child.kill()}
}
(async()=>{const b=await pw.chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,chromiumSandbox:true});
try{if(!process.argv.includes('--isolated'))await test(b,true);await test(b,false);await testClose(b);console.log('E2E OK')}finally{await b.close()}})().catch(err=>{console.error(err);process.exitCode=1})
