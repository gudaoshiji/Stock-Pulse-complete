import { intelApi } from './api.js';

const $=id=>document.getElementById(id);
const node=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;};
const state={items:[],total:0,selected:null,query:'',mode:'idle',security:null,view:'compare',detailOpen:false,busy:false,retry:null};
const scopeNames={market:'大盘',industry:'行业',stock:'个股'};
const targetNames={CN_A:'A 股市场',agriculture_livestock:'养殖',artificial_intelligence:'人工智能',semiconductors:'半导体',liquor:'白酒',battery:'电池'};
const marketNames={CN_A:'沪深北 A 股',CN_NEEQ:'新三板标注',HK:'港股'};
const exchangeNames={SSE:'上交所',SZSE:'深交所',BSE:'北交所',NEEQ:'新三板',HKEX:'港交所',UNKNOWN:'交易所待确认'};
function message(text,error=false){$('intel-status').textContent=text;$('intel-status').classList.toggle('is-error',error);}
function busy(value){state.busy=value;for(const id of ['intel-market','intel-source','intel-scope','intel-sort','intel-more','intel-retry','intel-fetch','intel-dev-browse'])$(id).disabled=value||(id==='intel-fetch'&&!state.security);$('intel-workspace').setAttribute('aria-busy',String(value));$('intel-retry').hidden=value||!state.retry;}
function timeText(item){const value=item.published_at;if(!value||item.time_precision==='unknown')return '发布时间未知';if(item.time_precision==='day')return `${value.slice(0,10)}（仅日期）`;const date=new Date(value);if(Number.isNaN(date.getTime()))return '发布时间未知';const options={timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false};if(['second','millisecond'].includes(item.time_precision))options.second='2-digit';return `${new Intl.DateTimeFormat('zh-CN',options).format(date)}（北京时间）`;}
function labels(item){return (item.labels||[]).map(label=>{const target=label.scope==='stock'&&label.target===item.security_id?`${exchangeNames[item.exchange]||item.exchange} ${item.stock_code}`:targetNames[label.target]||String(label.target||'').replace(/^name:/,'');return node('span','intel-tag',`${scopeNames[label.scope]||label.scope}候选 · ${target}`);});}
function safeURL(value){try{const url=new URL(value);if(url.protocol==='https:'&&!url.username&&!url.password)return url.href;}catch{}return null;}
function placeholder(title,detail){const box=node('div','intel-placeholder');box.append(node('span','','↖'),node('h3','',title),node('p','',detail));return box;}
function textDisclosure(item){
  const disclosure=node('details','intel-text-disclosure');disclosure.id='intel-text-disclosure';disclosure.open=state.detailOpen;disclosure.append(node('summary','','查看原文与清洗对照'));disclosure.addEventListener('toggle',()=>{state.detailOpen=disclosure.open;});
  const failed=item.parse_status!=='extracted';if(failed)disclosure.append(node('p','intel-warning',item.parse_status==='low_quality'?'正文质量不足，暂不展示清洗结果。原文保留供核对。':item.parse_status==='empty_text'?'未提取到可用正文，请查看原文。':'正文暂不可用，未生成替代内容。'));
  const toolbar=node('div','intel-view-toolbar');toolbar.setAttribute('role','group');toolbar.setAttribute('aria-label','文本查看方式');
  for(const [value,title] of [['compare','并排对照'],['raw','仅原文'],['clean','仅清洗文本']]){const button=node('button','',title);button.type='button';button.setAttribute('aria-pressed',String(state.view===value));button.onclick=()=>{state.view=value;renderDetail();$('intel-text-disclosure').open=true;state.detailOpen=true;};toolbar.append(button);}
  const texts=node('div',`intel-texts intel-view-${state.view}`);
  for(const [kind,title,content] of [['raw','原始文本',item.raw_content],['clean','清洗后文本',failed?'':item.clean_content]]){const panel=node('section',`intel-text-panel intel-text-${kind}`);panel.append(node('h4','',title));const pre=node('pre','',content||(failed?'暂无可用正文，请查看原文。':'暂无文本'));pre.id=kind==='raw'?'intel-raw':'intel-clean';pre.tabIndex=0;pre.setAttribute('aria-label',title);panel.append(pre);texts.append(panel);}
  const breakdown=item.relevance_breakdown||{};const basis=`相关性 ${item.relevance_score??0} 分（证券 ${breakdown.security_match?.points??0}、标题 ${breakdown.title_keywords?.points??0}、正文 ${breakdown.body_keywords?.points??0}、新鲜度 ${item.freshness_score??0}/3）；阅读/评论热度未接入。`;
  const evidence=node('details','intel-evidence');evidence.append(node('summary','','相关性与来源依据'),node('p','',`${basis} 证券标识：${item.security_id||'未关联'}；别名：${(item.security_aliases||[]).join('、')||'无'}；来源时间：${item.published_raw||'未提供'}；抓取时间：${item.fetched_at||'未知'}。`));disclosure.append(toolbar,texts,evidence);return disclosure;
}
function renderDetail(){
  const item=state.items.find(row=>row.id===state.selected),root=$('intel-detail');if(!item){root.replaceChildren(placeholder('资讯详情',state.security?`${state.security.company_name} · ${state.security.stock_code}`:'选择证券或资讯查看详情。'));return;}
  const header=node('header','intel-detail-heading');header.append(node('p','intel-detail-kicker',`${marketNames[item.market]||'市场待确认'} · ${exchangeNames[item.exchange]||item.exchange||'交易所待确认'} · ${item.stock_code||'代码待确认'}${item.company_name?' · '+item.company_name:''}`),node('h3','',item.title),node('p','intel-detail-meta',`${item.source} · ${timeText(item)}`));const tags=node('div','intel-tags');tags.append(...labels(item));header.append(tags);
  const url=safeURL(item.url);if(url){const link=node('a','intel-original-link',item.content_kind==='pdf'?'打开原始公告 ↗':'打开原文 ↗');link.href=url;link.target='_blank';link.rel='noopener noreferrer';header.append(link);}else header.append(node('p','intel-warning','原文暂不可跳转。'));
  const body=node('div','intel-detail-body'),summary=(item.clean_content||'').trim();body.append(summary?node('p','intel-detail-summary',summary.length>520?`${summary.slice(0,520)}…`:summary):node('p','intel-warning','暂无可靠的清洗摘要，请查看原文。'),textDisclosure(item));root.replaceChildren(header,body);
}
function renderList(){
  $('intel-workspace').dataset.results=String(state.items.length>0);$('intel-toolbar').hidden=state.mode==='idle';
  $('intel-count').textContent=state.mode==='browse'?`课程验收 · 全部入库 ${state.total} 条`:state.mode==='security'?`${state.security?.company_name||''} · ${state.security?.stock_code||''} · 相关 ${state.total} 条`:state.mode==='search'?`${state.query} · ${state.total} 条`:'选择证券后显示其关联资讯';
  $('intel-fetch').disabled=state.busy||!state.security;const list=$('intel-feed');
  if(!state.items.length){const empty=state.mode==='idle'?'选择一只股票后，仅查看其关联资讯；也可使用顶部搜索框搜索已采集内容。':state.mode==='browse'?'当前数据库中没有符合条件的入库记录。':state.mode==='security'?`本地暂无 ${state.security?.company_name||'该证券'} 的关联资讯；不会用其他证券记录填充。`:'没有找到与搜索词相关的已采集资讯。关键词仅搜索本地记录。';list.replaceChildren(node('li','intel-empty',empty));}
  else list.replaceChildren(...state.items.map(item=>{const li=node('li',''),card=node('article','intel-card'),button=node('button','intel-item');button.type='button';button.dataset.documentId=item.id;button.setAttribute('aria-pressed',String(item.id===state.selected));const heading=node('span','intel-item-heading');heading.append(node('strong','',item.title));const meta=node('span','intel-item-meta');meta.append(node('span','intel-security-line',`${item.company_name||'证券资讯'} · ${item.stock_code||'未关联证券'} · ${marketNames[item.market]||'市场待确认'}`),node('span','intel-source-line',`${item.source} · ${timeText(item)}`));const excerpt=(item.clean_content||'').replace(/\s+/g,' ').trim();button.append(heading,meta,node('span','intel-item-summary',excerpt?`${excerpt.slice(0,220)}${excerpt.length>220?'…':''}`:item.parse_status==='low_quality'?'正文暂不可用，打开原文查看。':'暂无可用摘要。'));const score=node('span','intel-relevance-badge',`相关 ${item.relevance_score??0} · 新鲜 ${item.freshness_score??0}/3`);score.title='证券身份、标题关键词、正文关键词和真实发布时间的可解释分值；未使用虚构阅读/评论热度';button.append(score);const tags=node('span','intel-tags');tags.append(...labels(item).slice(0,3));button.append(tags);if(item.parse_status!=='extracted')button.append(node('span','intel-item-warning','正文需核对原文'));button.onclick=()=>{state.selected=item.id;state.detailOpen=false;renderList();renderDetail();};card.append(button);const url=safeURL(item.url);if(url){const link=node('a','intel-card-link','原文 ↗');link.href=url;link.target='_blank';link.rel='noopener noreferrer';card.append(link);}li.append(card);return li;}));
  $('intel-more').hidden=state.items.length>=state.total;
}
function setStats(result){for(const key of ['total','new','duplicate','failed'])$(`intel-${key}`).textContent=result?String(result[key]):'—';$('intel-stat-context').textContent=result?`${result.company_name||result.source} · ${marketNames[result.market]||result.market} · ${exchangeNames[result.exchange]||result.exchange} ${result.stock_code||''}`:'最近一次更新未完成';}
async function list({append=false}={}){
  const query=state.mode==='search'?state.query:state.mode==='browse'?'':'';
  const security=state.mode==='security'?state.security:null;
  const params={query,market:$('intel-market').value,source:$('intel-source').value,scope:$('intel-scope').value||(security?'stock':''),sort:$('intel-sort').value,limit:'20',offset:String(append?state.items.length:0)};
  if(security){params.security_id=security.security_id;params.keywords=`${security.company_name}|${security.stock_code}`;}
  const result=await intelApi.list(params);if(!Array.isArray(result.items)||!Number.isInteger(result.total))throw new Error('response');state.total=result.total;
  if(append){const known=new Set(state.items.map(row=>row.id));state.items.push(...result.items.filter(row=>!known.has(row.id)));}else state.items=result.items;
  if(!state.items.some(row=>row.id===state.selected))state.selected=state.items[0]?.id??null;renderList();renderDetail();return result;
}
async function browseAll(){if(state.busy)return;state.mode='browse';state.query='';state.security=null;state.retry=null;$('intel-market').value='';$('intel-source').value='all';$('intel-scope').value='';$('intel-sort').value='time';busy(true);message('正在读取课程验收范围内的全部入库记录…');try{await list();message('开发验收模式：以下为全部本地入库记录，不代表实时资讯流。');}catch{state.items=[];state.total=0;renderList();renderDetail();message('验收记录暂时无法加载。',true);state.retry='browse';}finally{busy(false);}}
async function search(query){query=query.trim();if(!query){message('请输入股票代码、公司名称或关键词后再搜索。',true);return;}if(state.busy)return;state.mode='search';state.query=query;state.security=null;state.retry=null;busy(true);message('正在搜索已采集资讯…');try{const result=await list();message(result.total?`找到 ${result.total} 条已采集资讯。`:'没有本地相关记录。关键词仅检索本地已采集内容。');}catch{state.items=[];state.total=0;renderList();renderDetail();message('暂时无法完成资讯搜索，请稍后重试。',true);state.retry='search';}finally{busy(false);}}
async function selectSecurity(security){if(state.busy)return;state.security=security;state.query='';state.mode='security';$('intel-market').value=['CN_A','CN_NEEQ','HK'].includes(security.market)?security.market:'';$('intel-scope').value='stock';busy(true);
  if(security.kind==='mock'||security.market==='US'){state.items=[];state.total=0;state.selected=null;renderList();renderDetail();message('该标的只有 Mock 行情样本，真实场外资讯源尚未接入。');busy(false);return;}
  message(`正在读取 ${security.company_name}（${security.security_id}）的关联资讯…`);
  try{let result=await list();if(!result.total){message('本地暂无该证券资讯，正在获取最新公告…');const fetched=await intelApi.fetch(security.stock_code,security.market||'');setStats(fetched);result=await list();message(result.total?'公告已更新，资讯已整理完成。':'暂无该证券的已入库公告。',!result.total);}else message(`已显示 ${result.total} 条关联资讯；可手动更新检查公告。`);}
  catch(error){state.items=[];state.total=0;renderList();renderDetail();message(error?.name==='TimeoutError'?'公告获取时间较长，可稍后重试。':error instanceof TypeError?'资讯服务暂时无法连接，请稍后重试。':'暂时无法读取该证券资讯。',true);state.retry='security';}finally{busy(false);}
}
async function refresh(){if(!state.security){message('请先通过顶部搜索选择证券。',true);return;}if(state.busy)return;busy(true);message(`正在更新 ${state.security.company_name} 公告…`);try{const result=await intelApi.fetch(state.security.stock_code,state.security.market||'');setStats(result);await list();message('公告更新完成，已刷新该证券资讯列表。',result.failed>0);}catch(error){message(error?.status===409?'公告服务正处理其他请求，请稍后重试。':error instanceof TypeError?'暂时无法连接资讯服务，请稍后重试。':'公告暂时无法更新，请稍后重试。',true);state.retry='refresh';}finally{busy(false);}}
async function more(){if(state.busy||state.items.length>=state.total)return;busy(true);try{await list({append:true});}catch{message('暂时无法加载更多资讯。',true);}finally{busy(false);}}
async function applyFilters(){if(state.busy||state.mode==='idle')return;busy(true);try{const result=await list();message(`当前条件下找到 ${result.total} 条资讯。`);}catch{message('筛选结果暂时无法加载。',true);}finally{busy(false);}}
export function initIntel(){
  $('intel-fetch').onclick=refresh;$('intel-more').onclick=more;$('intel-dev-browse').onclick=browseAll;
  $('intel-retry').onclick=()=>state.retry==='browse'?browseAll():state.retry==='security'?selectSecurity(state.security):state.retry==='refresh'?refresh():search(state.query);
  for(const id of ['intel-market','intel-source','intel-scope','intel-sort'])$(id).onchange=applyFilters;
  document.addEventListener('pulse-security-selected',event=>selectSecurity(event.detail));
  document.addEventListener('pulse-intel-search',event=>search(event.detail));
  state.items=[];state.total=0;state.selected=null;renderList();renderDetail();
}
