// Dates on the chart are Shanghai trading dates, never browser-local dates.
const formatter = new Intl.DateTimeFormat('sv-SE',{
  timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'
});

export function publication(item){
  if(!item.published_at||item.time_precision==='unknown')return null;
  if(item.time_precision==='day')return {day:item.published_at.slice(0,10),time:null};
  const date=new Date(item.published_at);
  if(!Number.isFinite(date.getTime()))return null;
  const [day,time]=formatter.format(date).split(' ');
  // Midnight in the disclosure feed is typically just a date stamp.
  return {day,time:time==='00:00:00'?null:time};
}

export function displayTime(item){
  const p=publication(item);
  if(!p)return '发布时间未知';
  if(!p.time)return p.day+'（仅日期）';
  return p.day+' '+p.time.slice(0,item.time_precision==='minute'?5:8)+' 北京时间';
}

export function align(items,bars,identity){
  return items.filter(item=>item.security_id===identity&&item.source==='巨潮资讯网').map(item=>{
    const p=publication(item);
    const sameDay=p?.time && p.time<'09:30:00';
    const i=!p||!bars.length||p.day<bars[0].date?-1:
      bars.findIndex(b=>b.date>p.day||(sameDay&&b.date===p.day));
    return {item,index:i,anchor:bars[i]?.date||null};
  }).sort((a,b)=>(b.item.published_at||'').localeCompare(a.item.published_at||''));
}

export function eventMarkers(events){
  const groups=new Map();
  for(const e of events)if(e.anchor)groups.set(e.anchor,(groups.get(e.anchor)||0)+1);
  return Array.from(groups,([time,count])=>({time,position:'aboveBar',shape:'circle',
    color:'#65c9ff',size:.75,text:count>1?`公告 ${count}`:'公告'})).sort((a,b)=>a.time.localeCompare(b.time));
}
