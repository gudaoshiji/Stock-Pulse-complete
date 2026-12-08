import { intelApi } from './api.js';

const $=id=>document.getElementById(id);
const node=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;};
const state={items:[],total:0,selected:null,query:'',view:'compare',detailOpen:false,busy:false,retry:null,hasSearched:false};
const scopeNames={market:'大盘',industry:'行业',stock:'个股'};
const targetNames={CN_A:'A 股市场',agriculture_livestock:'养殖',artificial_intelligence:'人工智能',semiconductors:'半导体',liquor:'白酒',battery:'电池'};
const marketNames={CN_A:'沪深北 A 股',CN_NEEQ:'新三板',HK:'港股'};
const exchangeNames={SSE:'上交所',SZSE:'深交所',BSE:'北交所',NEEQ:'新三板',HKEX:'港交所',UNKNOWN:'交易所待确认'};
function message(text,error=false){$('intel-status').textContent=text;$('intel-status').classList.toggle('is-error',error);}
function busy(value,action=''){
  state.busy=value;
  for(const id of ['intel-query','intel-search','intel-fetch','intel-market','intel-scope','intel-sort','intel-more','intel-retry'])$(id).disabled=value;
  $('intel-workspace').setAttribute('aria-busy',String(value));
  $('intel-fetch').textContent=value&&action==='fetch'?'正在更新…':'更新公告';
  $('intel-search').textContent=value&&action!=='fetch'?'搜索中…':'搜索资讯';
  $('intel-retry').hidden=value||!state.retry;
}
function timeText(item){
  const value=item.published_at;
  if(!value||item.time_precision==='unknown')return '发布时间未知';
  if(item.time_precision==='day')return `${value.slice(0,10)}（仅日期）`;
  const date=new Date(value);if(Number.isNaN(date.getTime()))return '发布时间未知';
  const options={timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false};
  if(['second','millisecond'].includes(item.time_precision))options.second='2-digit';
  return `${new Intl.DateTimeFormat('zh-CN',options).format(date)}（北京时间）`;
}
function labels(item){
  return (item.labels||[]).map(label=>{
    const target=label.scope==='stock'&&label.target===item.security_id
      ?`${exchangeNames[item.exchange]||item.exchange} ${item.stock_code}`
      :targetNames[label.target]||String(label.target||'').replace(/^name:/,'');
    return node('span','intel-tag',`${scopeNames[label.scope]||label.scope}候选 · ${target}`);
  });
}
function safeURL(value){try{const url=new URL(value);if(url.protocol==='https:'&&!url.username&&!url.password)return url.href;}catch{}return null;}
function placeholder(title,detail){const box=node('div','intel-placeholder');box.append(node('span','','↖'),node('h3','',title),node('p','',detail));return box;}
function textDisclosure(item){
  const disclosure=node('details','intel-text-disclosure');disclosure.id='intel-text-disclosure';disclosure.open=state.detailOpen;
  disclosure.append(node('summary','','查看原文与清洗对照'));
  disclosure.addEventListener('toggle',()=>{state.detailOpen=disclosure.open;});
  const failed=item.parse_status!=='extracted';
  if(failed){
    const note=item.parse_status==='low_quality'?'正文质量不足，暂不展示清洗结果。原始文本仍保留，可打开原文核对。':item.parse_status==='empty_text'?'未提取到可用正文，可能是扫描件。请打开原文查看。':'暂未获得可用正文，未生成替代内容。请打开原文核对。';
    disclosure.append(node('p','intel-warning',note));
  }
  const toolbar=node('div','intel-view-toolbar');toolbar.setAttribute('role','group');toolbar.setAttribute('aria-label','文本查看方式');
  for(const [value,title] of [['compare','并排对照'],['raw','仅原文'],['clean','仅清洗文本']]){
    const button=node('button','',title);button.type='button';button.setAttribute('aria-pressed',String(state.view===value));
    button.onclick=()=>{state.view=value;renderDetail();$('intel-text-disclosure').open=true;state.detailOpen=true;};toolbar.append(button);
  }
  const texts=node('div',`intel-texts intel-view-${state.view}`);
  for(const [kind,title,content] of [['raw','原始文本',item.raw_content],['clean','清洗后文本',failed?'':item.clean_content]]){
    const panel=node('section',`intel-text-panel intel-text-${kind}`);panel.append(node('h4','',title));
    const pre=node('pre','',content||(failed?'暂无可用正文，请核对原文。':'暂无文本'));
    pre.id=kind==='raw'?'intel-raw':'intel-clean';
    pre.tabIndex=0;pre.setAttribute('aria-label',title);panel.append(pre);texts.append(panel);
  }
  const evidence=node('details','intel-evidence');evidence.append(node('summary','','来源与数据依据'));
  evidence.append(node('p','',`证券标识：${item.security_id||'未关联'}；别名：${(item.security_aliases||[]).join('、')||'无'}；来源时间：${item.published_raw||'未提供'}；抓取时间：${item.fetched_at||'未知'}。`));
  disclosure.append(toolbar,texts,evidence);return disclosure;
}
function renderDetail(){
  const item=state.items.find(x=>x.id===state.selected),root=$('intel-detail');
  if(!item){root.replaceChildren(placeholder(state.hasSearched?'没有可展示的资讯':'开始搜索','选择一条资讯后，可查看摘要、来源及原文。'));return;}
  const header=node('header','intel-detail-heading');
  header.append(node('p','intel-detail-kicker',`${marketNames[item.market]||'市场待确认'} · ${exchangeNames[item.exchange]||item.exchange||'交易所待确认'} · ${item.stock_code||'证券代码待确认'}${item.company_name?' · '+item.company_name:''}`),node('h3','',item.title));
  header.append(node('p','intel-detail-meta',`${item.source} · ${timeText(item)}`));
  const tags=node('div','intel-tags');tags.append(...labels(item));header.append(tags);
  const url=safeURL(item.url);
  if(url){const link=node('a','intel-original-link',item.content_kind==='pdf'?'打开原始公告 ↗':'打开原文 ↗');link.href=url;link.target='_blank';link.rel='noopener noreferrer';header.append(link);}
  else header.append(node('p','intel-warning','原文暂不可跳转。'));
  const body=node('div','intel-detail-body');
  const summary=(item.clean_content||'').trim();
  if(summary)body.append(node('p','intel-detail-summary',summary.length>520?`${summary.slice(0,520)}…`:summary));
  else body.append(node('p','intel-warning','暂无可靠的清洗摘要，请查看原始公告。'));
  body.append(textDisclosure(item));root.replaceChildren(header,body);
}
function renderList(){
  $('intel-toolbar').hidden=!state.hasSearched;
  $('intel-workspace').dataset.results=String(state.items.length>0);
  $('intel-count').textContent=state.total?`找到 ${state.total} 条相关资讯`:'暂无相关资讯';
  const list=$('intel-feed');
  if(!state.items.length){
    const text=state.hasSearched?'没有找到相关资讯。可检查代码或名称，换个关键词再试。关键词只检索已采集内容。':'输入证券代码、公司名称或关键词，开始搜索。';
    list.replaceChildren(node('li','intel-empty',text));
  }else list.replaceChildren(...state.items.map(item=>{
    const li=node('li',''),card=node('article','intel-card');
    const button=node('button','intel-item');button.type='button';button.dataset.documentId=item.id;button.setAttribute('aria-pressed',String(item.id===state.selected));
    const heading=node('span','intel-item-heading');heading.append(node('strong','',item.title));
    const meta=node('span','intel-item-meta');
    meta.append(node('span','intel-security-line',`${item.company_name||'证券资讯'} · ${item.stock_code||'代码待确认'} · ${marketNames[item.market]||'市场待确认'}`),
      node('span','intel-source-line',`${item.source} · ${timeText(item)}`));
    const excerpt=(item.clean_content||'').replace(/\s+/g,' ').trim();
    button.append(heading,meta,node('span','intel-item-summary',excerpt?`${excerpt.slice(0,220)}${excerpt.length>220?'…':''}`:item.parse_status==='low_quality'?'正文暂不可用，打开原文查看。':'暂无可用摘要。'));
    const tags=node('span','intel-tags');tags.append(...labels(item).slice(0,3));button.append(tags);
    if(item.parse_status!=='extracted')button.append(node('span','intel-item-warning','正文需核对原文'));
    button.onclick=()=>{state.selected=item.id;state.detailOpen=false;renderList();renderDetail();};
    card.append(button);
    const url=safeURL(item.url);if(url){const link=node('a','intel-card-link','原文 ↗');link.href=url;link.target='_blank';link.rel='noopener noreferrer';card.append(link);}
    li.append(card);return li;
  }));
  $('intel-more').hidden=!state.hasSearched||state.items.length>=state.total;
}
function setStats(result){
  for(const name of ['total','new','duplicate','failed'])$(`intel-${name}`).textContent=result?String(result[name]):'—';
  $('intel-stat-context').textContent=result?`${result.company_name||result.source} · ${marketNames[result.market]||result.market} · ${exchangeNames[result.exchange]||result.exchange} ${result.stock_code||''}`:'最近一次更新未完成';
}
async function list(query,append=false){
  const result=await intelApi.list({query,market:$('intel-market').value,scope:$('intel-scope').value,sort:$('intel-sort').value,limit:'20',offset:String(append?state.items.length:0)});
  if(!Array.isArray(result.items)||!Number.isInteger(result.total))throw new Error('response');
  state.query=query;state.total=result.total;state.hasSearched=true;
  if(append){const known=new Set(state.items.map(x=>x.id));state.items.push(...result.items.filter(x=>!known.has(x.id)));}
  else state.items=result.items;
  if(!state.items.some(x=>x.id===state.selected))state.selected=state.items[0]?.id??null;
  renderList();renderDetail();return result;
}
function friendlyError(error,forFetch=false){
  if(error?.name==='TimeoutError')return '请求时间较长，服务仍在处理。稍后可再次搜索查看结果。';
  if(error?.status===404)return '暂未找到匹配的证券或资讯。可检查代码，或尝试公司全称；普通关键词仅搜索已采集内容。';
  if(error?.status===409)return '公告服务正在处理其他请求，请稍后重试。';
  if(error instanceof TypeError)return '暂时无法连接资讯服务，请稍后再试。';
  return forFetch?'暂时无法更新公告，请稍后重试。':'暂时无法完成搜索，请稍后重试。';
}
async function run(action='query'){
  if(state.busy)return;
  const query=$('intel-query').value.trim();
  if((action==='query'||action==='fetch')&&!query){
    message('请输入股票代码、公司名称或关键词后再搜索。',true);$('intel-query').focus();return;
  }
  if(['more','filter'].includes(action)&&!query)return;
  const append=action==='more';state.retry=null;busy(true,action);
  message(action==='fetch'?'正在更新相关公告…':action==='more'?'正在加载更多资讯…':'正在查找相关资讯…');
  if(!append){state.items=[];state.total=0;state.selected=null;state.hasSearched=false;$('intel-count').textContent='正在搜索…';$('intel-feed').replaceChildren(node('li','intel-empty intel-loading','正在查找资讯…'));$('intel-detail').replaceChildren(placeholder('正在查找','请稍候。'));$('intel-more').hidden=true;}
  let fetched=null;
  try{
    if(action==='fetch'){
      fetched=await intelApi.fetch(query,$('intel-market').value);setStats(fetched);
      $('intel-market').value=fetched.market||'';$('intel-scope').value='';
      await list(fetched.stock_code||query);message('公告已更新，相关资讯已为你整理。');
    }else if(action==='query'){
      let found=await list(query);
      if(!found.total){
        // The existing source resolver can identify a security by ticker or issuer name;
        // it is not used as a generic web/news keyword search.
        message('本地暂无记录，正在确认是否为可识别证券…');
        try{
          fetched=await intelApi.fetch(query,$('intel-market').value);setStats(fetched);
          $('intel-market').value=fetched.market||'';found=await list(fetched.stock_code||query);
          message(found.total?'已找到该证券的公告资讯。':'暂未找到相关公告，可稍后再试。',!found.total);
        }catch(error){
          if(error?.status===502||error?.status===409||error?.name==='TimeoutError'||error instanceof TypeError)throw error;
          message('本地没有相关资讯。证券代码或公司名称可尝试“更新公告”；关键词仅搜索已采集内容。');
        }
      }else message(`找到 ${found.total} 条相关资讯。`);
    }else if(action==='more'){
      await list(state.query,true);message(`已加载 ${state.items.length} 条资讯。`);
    }else{
      const found=await list(query);message(`找到 ${found.total} 条相关资讯。`);
    }
  }catch(error){
    if(action==='fetch')setStats(null);
    state.hasSearched=true;state.items=[];state.total=0;state.selected=null;renderList();renderDetail();
    message(friendlyError(error,action==='fetch'),true);state.retry=action==='more'?'query':action;
  }finally{busy(false);}
}

export function initIntel(){
  $('intel-form').addEventListener('submit',event=>{event.preventDefault();run('query');});
  $('intel-fetch').onclick=()=>run('fetch');
  $('intel-more').onclick=()=>run('more');$('intel-retry').onclick=()=>run(state.retry||'query');
  for(const id of ['intel-market','intel-scope','intel-sort'])$(id).onchange=()=>{if($('intel-query').value.trim())run('filter');};
}
