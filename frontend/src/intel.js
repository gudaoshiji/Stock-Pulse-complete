import { intelApi } from './api.js';

const $=id=>document.getElementById(id);
const node=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;};
const state={items:[],total:0,selected:null,query:'',view:'compare',busy:false,retry:null};
const scopeNames={market:'大盘',industry:'行业',stock:'个股'};
const targetNames={CN_A:'A 股市场',agriculture_livestock:'养殖',artificial_intelligence:'人工智能',semiconductors:'半导体',liquor:'白酒',battery:'电池'};
const marketNames={CN_A:'沪深北 A 股',CN_NEEQ:'新三板',HK:'港股'};
const exchangeNames={SSE:'上交所',SZSE:'深交所',BSE:'北交所',NEEQ:'新三板',HKEX:'港交所',UNKNOWN:'交易所待确认'};
function message(text,error=false){$('intel-status').textContent=text;$('intel-status').classList.toggle('is-error',error);}
function busy(value,action=''){
  state.busy=value;
  for(const id of ['intel-query','intel-search','intel-fetch','intel-market','intel-source','intel-scope','intel-sort','intel-more','intel-retry'])$(id).disabled=value;
  $('intel-workspace').setAttribute('aria-busy',String(value));
  $('intel-fetch').textContent=value&&action==='fetch'?'获取中…':'实时获取';
  $('intel-search').textContent=value&&action!=='fetch'?'搜索中…':'搜索';
  $('intel-retry').hidden=value||!state.retry;
}
function timeText(item){
  const value=item.published_at;
  if(!value||item.time_precision==='unknown')return '发布时间未知';
  if(item.time_precision==='day')return `${value.slice(0,10)}（仅日期）`;
  const date=new Date(value);if(Number.isNaN(date.getTime()))return '发布时间无效';
  const options={timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false};
  if(['second','millisecond'].includes(item.time_precision))options.second='2-digit';
  return `${new Intl.DateTimeFormat('zh-CN',options).format(date)}（北京时间）`;
}
function labels(item){
  return (item.labels||[]).map(label=>{
    const target=label.scope==='stock'&&label.target===item.security_id
      ?`${exchangeNames[item.exchange]||item.exchange} ${item.stock_code}`
      :targetNames[label.target]||label.target.replace(/^name:/,'');
    return node('span','intel-tag',`${scopeNames[label.scope]||label.scope}候选 · ${target}`);
  });
}
function safeURL(value){
  try{const url=new URL(value);if(url.protocol==='https:'&&!url.username&&!url.password)return url.href;}catch{}
  return null;
}
function placeholder(title,detail){const box=node('div','intel-placeholder');box.append(node('span','','↖'),node('h3','',title),node('p','',detail));return box;}
function renderDetail(){
  const item=state.items.find(x=>x.id===state.selected),root=$('intel-detail');
  if(!item){root.replaceChildren(placeholder('选择一条信息','查询后可查看原始与清洗文本对照。'));return;}
  const header=node('header','intel-detail-heading');
  header.append(node('p','intel-detail-kicker',`${marketNames[item.market]||'市场待确认'} · ${exchangeNames[item.exchange]||item.exchange||'交易所待确认'} · ${item.stock_code||'未确认证券代码'}${item.company_name?' · '+item.company_name:''}`),node('h3','',item.title));
  const meta=node('p','intel-detail-meta',`${item.source} · ${timeText(item)}`);header.append(meta);
  const tags=node('div','intel-tags');tags.append(...labels(item));header.append(tags);
  const url=safeURL(item.url);
  if(url){const link=node('a','intel-original-link',item.content_kind==='pdf'?'打开原始 PDF ↗':'打开原文 ↗');link.href=url;link.target='_blank';link.rel='noopener noreferrer';header.append(link);}
  else header.append(node('p','intel-warning','原文链接无效，已禁用跳转。'));
  const failed=item.parse_status!=='extracted';
  const body=node('div','intel-detail-body');
  if(failed){
    const description=item.parse_status==='low_quality'?'正文提取质量较低，清洗正文不可用。原始结果保留供核对，不代表可用正文。':item.parse_status==='empty_text'?'未提取到可用正文，可能是扫描件；请查阅原文。':`正文获取或解析失败（${item.parse_status||'状态未知'}），不生成替代正文。`;
    body.append(node('p','intel-warning',description));
  }
  const toolbar=node('div','intel-view-toolbar');toolbar.setAttribute('role','group');toolbar.setAttribute('aria-label','文本查看方式');
  for(const [value,title] of [['compare','并排对照'],['raw','原始文本'],['clean','清洗文本']]){
    const b=node('button','',title);b.type='button';b.dataset.intelView=value;b.setAttribute('aria-pressed',String(state.view===value));b.onclick=()=>{state.view=value;renderDetail();};toolbar.append(b);
  }
  body.append(toolbar);
  const texts=node('div',`intel-texts intel-view-${state.view}`);
  for(const [kind,title,content] of [['raw','原始文本',item.raw_content],['clean','清洗后文本',failed?'':item.clean_content]]){
    const panel=node('section',`intel-text-panel intel-text-${kind}`);panel.append(node('h4','',title));
    const pre=node('pre','',content|| (failed?'正文不可用，请核对原文。':'无文本'));
    pre.id=kind==='raw'?'intel-raw':'intel-clean';pre.tabIndex=0;pre.setAttribute('aria-label',title);panel.append(pre);texts.append(panel);
  }
  body.append(texts);
  const evidence=node('details','intel-evidence');evidence.append(node('summary','','来源时间与候选标签依据'));
  const facts=node('p','',`统一证券标识：${item.security_id||'未关联'}；历史/输入代码别名：${(item.security_aliases||[]).join('、')||'无'}；来源原始时间：${item.published_raw||'未提供'}；精度：${item.time_precision||'未知'}；时区依据：${item.time_zone||'未提供'}；抓取时间：${item.fetched_at||'未知'}。`);
  evidence.append(facts,node('pre','',JSON.stringify(item.labels||[],null,2)));body.append(evidence);
  root.replaceChildren(header,body);
}
function renderList(){
  $('intel-count').textContent=state.query?`“${state.query}” · 本地已采集 ${state.total} 条，当前显示 ${state.items.length} 条`:`本地已采集总览 · ${marketNames[$('intel-market').value]||'全部市场'} ${state.total} 条，显示 ${state.items.length} 条（非全市场实时数据）`;
  const list=$('intel-feed');
  if(!state.items.length){list.replaceChildren(node('li','intel-empty',state.query?'暂无匹配的已采集信息。输入股票代码或公司名称后点击“实时获取”，可从巨潮公告源获取。':'暂无匹配的本地已采集信息。输入代码或公司名称后点击“实时获取”，获取结果将显示在这里。'));}
  else list.replaceChildren(...state.items.map(item=>{
    const li=node('li',''),b=node('button','intel-item');b.type='button';b.dataset.documentId=item.id;b.setAttribute('aria-pressed',String(item.id===state.selected));
    b.append(node('strong','',item.title));const meta=node('span','intel-item-meta');meta.append(node('span','',`${marketNames[item.market]||'市场待确认'} · ${exchangeNames[item.exchange]||item.exchange||'交易所待确认'}`),node('span','',`${item.stock_code||'未确认证券代码'}${item.company_name?' · '+item.company_name:''}`),node('span','',`${item.source} · ${timeText(item)}`));b.append(meta);
    const tags=node('span','intel-tags');tags.append(...labels(item).slice(0,3));if((item.labels||[]).length>3)tags.append(node('span','intel-tag',`另 ${(item.labels||[]).length-3} 个候选`));b.append(tags);
    if(item.parse_status!=='extracted')b.append(node('span','intel-item-warning',item.parse_status==='low_quality'?'低质量正文 · 请核对原文':'正文不可用 · 请核对原文'));
    b.onclick=()=>{state.selected=item.id;renderList();renderDetail();};li.append(b);return li;
  }));
  $('intel-more').hidden=state.items.length>=state.total;
}
function setStats(result){
  for(const name of ['total','new','duplicate','failed'])$(`intel-${name}`).textContent=result?String(result[name]):'—';
  $('intel-stat-context').textContent=result?`最近一次获取 · ${marketNames[result.market]||result.market||''} ${exchangeNames[result.exchange]||result.exchange||''} · ${result.company_name||result.source} ${result.stock_code||''}`:'最近一次获取 · 获取失败，未得到统计';
}
async function list(query,append=false){
  const result=await intelApi.list({query,market:$('intel-market').value,source:$('intel-source').value,scope:$('intel-scope').value,sort:$('intel-sort').value,limit:'20',offset:String(append?state.items.length:0)});
  if(!Array.isArray(result.items)||!Number.isInteger(result.total))throw new Error('信息接口返回格式不正确');
  state.query=query;state.total=result.total;
  if(append){const known=new Set(state.items.map(x=>x.id));state.items.push(...result.items.filter(x=>!known.has(x.id)));}
  else state.items=result.items;
  if(!state.items.some(x=>x.id===state.selected))state.selected=state.items[0]?.id??null;
  renderList();renderDetail();return result;
}
async function run(action='query'){
  if(state.busy)return;
  const query=$('intel-query').value.trim();
  if(action==='fetch'&&!query){message('获取公告前请输入股票代码或完整公司名称；关键词请使用“查询”。',true);$('intel-query').focus();return;}
  const append=action==='more';state.retry=null;busy(true,action);
  message(action==='fetch'?'正在从巨潮获取真实公告并处理正文，请稍候…':query?'正在搜索本地已采集信息…':'正在加载本地已采集信息总览…');
  // Clear previous results before a new search so they cannot be mistaken for the new query.
  if(!append){state.items=[];state.total=0;state.selected=null;$('intel-count').textContent='正在查询…';$('intel-feed').replaceChildren(node('li','intel-empty intel-loading','正在加载信息…'));$('intel-detail').replaceChildren(placeholder('正在加载','正在请求真实后端数据。'));$('intel-more').hidden=true;}
  let obtained=null;
  try{
    let effective=append?state.query:query;
    if(action==='fetch'){
      obtained=await intelApi.fetch(query,$('intel-market').value);setStats(obtained);effective=obtained.stock_code||query;
      $('intel-market').value=obtained.market||'';$('intel-source').value='all';$('intel-scope').value='';
    }
    await list(effective,append);
    if(obtained)message(`实时获取完成：获取 ${obtained.total}，新增 ${obtained.new}，重复 ${obtained.duplicate}，失败 ${obtained.failed}。${obtained.failed?'失败条目的状态已保留，请核对原文。':''}`,obtained.failed>0);
    else if(!query)message(`本地已采集信息总览：当前筛选范围共 ${state.total} 条，仅包含本地已入库内容，不代表全市场或实时信息。`);
    else message(`本地搜索完成，共 ${state.total} 条已采集信息。${state.total?'':'暂无匹配数据；如需获取，请点击“实时获取”。'}`);
  }catch(error){
    const description=error.name==='TimeoutError'?'请求超时。采集可能仍在后端运行，可稍后搜索本地已采集信息核对。':error instanceof TypeError?'无法连接信息服务，请检查本地后端。':error.message;
    if(action==='fetch'&&!obtained)setStats(null);
    if(!append){$('intel-count').textContent='本次搜索失败';$('intel-feed').replaceChildren(node('li','intel-empty','本次请求失败，请重试。'));$('intel-detail').replaceChildren(placeholder('信息暂不可用',obtained?'获取已完成，但列表加载失败。可再次搜索本地信息。':description));}
    message(`${obtained?'获取已完成，列表加载失败。':''}${description}`,true);
    state.retry=obtained?'query':action;
  }finally{busy(false);}
}

export function initIntel(){
  $('intel-form').addEventListener('submit',event=>{event.preventDefault();run('query');});
  $('intel-fetch').onclick=()=>run('fetch');
  $('intel-more').onclick=()=>run('more');$('intel-retry').onclick=()=>run(state.retry||'query');
  for(const id of ['intel-market','intel-source','intel-scope','intel-sort'])$(id).onchange=()=>run('query');
}
