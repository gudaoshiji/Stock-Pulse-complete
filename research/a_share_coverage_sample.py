"""Throttled code/name coverage sample for CNINFO; never downloads announcement PDFs."""
import json
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.app.intel.adapter import CNINFOAdapter

SAMPLES={
    'sse_main':[
        ('600030','中信证券'),('600050','中国联通'),('600104','上汽集团'),('600276','恒瑞医药'),
        ('600309','万华化学'),('600438','通威股份'),('600570','恒生电子'),('600585','海螺水泥'),
        ('600690','海尔智家'),('600703','三安光电'),('600809','山西汾酒'),('600887','伊利股份'),
        ('601012','隆基绿能'),('601088','中国神华'),('601166','兴业银行'),('601225','陕西煤业'),
        ('601857','中国石油'),('601888','中国中免'),('603259','药明康德'),('603993','洛阳钼业'),
    ],
    'szse_main':[
        ('000002','万科A'),('000063','中兴通讯'),('000100','TCL科技'),('000538','云南白药'),
        ('000651','格力电器'),('000725','京东方A'),('000776','广发证券'),('000792','盐湖股份'),
        ('000938','紫光股份'),('000977','浪潮信息'),('001979','招商蛇口'),('002007','华兰生物'),
        ('002027','分众传媒'),('002230','科大讯飞'),('002352','顺丰控股'),('002415','海康威视'),
        ('002460','赣锋锂业'),('002714','牧原股份'),('002736','国信证券'),('003816','中国广核'),
    ],
    'chinext':[
        ('300015','爱尔眼科'),('300124','汇川技术'),('300142','沃森生物'),('300274','阳光电源'),
        ('300308','中际旭创'),('300394','天孚通信'),('300498','温氏股份'),('300760','迈瑞医疗'),
        ('301269','华大九天'),('301308','江波龙'),
    ],
    'star':[
        ('688008','澜起科技'),('688012','中微公司'),('688036','传音控股'),('688041','海光信息'),
        ('688111','金山办公'),('688169','石头科技'),('688223','晶科能源'),('688256','寒武纪'),
        ('688599','天合光能'),('688766','普冉股份'),
    ],
    'beijing':[
        ('920000','安徽凤凰'),('920001','纬达光电'),('920003','中诚咨询'),('920005','鼎佳精密'),
        ('920006','晟楠科技'),('920007','酉立智能'),('920008','成电光信'),('920009','丹娜生物'),
        ('920010','凯添燃气'),('920100','三协电机'),
    ],
}
EXPECTED={
    'sse_main':('CN_A','SSE'),'szse_main':('CN_A','SZSE'),
    'chinext':('CN_A','SZSE'),'star':('CN_A','SSE'),'beijing':('CN_A','BSE'),
}


def compact(rows):
    return [{'code':str(row.get('code') or ''),'name':str(row.get('zwjc') or ''),
             'category':str(row.get('category') or ''),'org_id':str(row.get('orgId') or '')}
            for row in rows if isinstance(row,dict)]


def run():
    adapter=CNINFOAdapter();results=[];done=0
    original_request=adapter._request
    for board,samples in SAMPLES.items():
        market,exchange=EXPECTED[board]
        for code,listed_name in samples:
            row={'board':board,'input_code':code,'listed_name':listed_name,
                 'expected_market':market,'expected_exchange':exchange}
            captures=[]
            def capture(url,form):
                payload=original_request(url,form)
                try: captures.append(json.loads(payload.decode('utf-8')))
                except (UnicodeDecodeError,json.JSONDecodeError): captures.append([])
                return payload
            adapter._request=capture
            started=time.monotonic()
            try:
                by_code=adapter.search_securities(code)
                raw_code=compact(captures[-1] if captures else [])
                exact=next((x for x in raw_code if x['code']==code),None)
                name=exact['name'] if exact and exact['name'] else listed_name
                captures.clear()
                by_name=adapter.search_securities(name)
                raw_name=compact(captures[-1] if captures else [])
                code_match=next((x for x in by_code if x['stock_code']==code),None)
                name_match=next((x for x in by_name if x['stock_code']==code),None)
                row.update(source_name=name,source_code_exact=bool(exact),
                           code_candidate=code_match,name_candidate=name_match,
                           code_search_success=bool(code_match and (code_match['market'],code_match['exchange'])==(market,exchange)),
                           name_search_success=bool(name_match and (name_match['market'],name_match['exchange'])==(market,exchange)),
                           raw_code_matches=[x for x in raw_code if x['code']==code],
                           raw_name_matches=[x for x in raw_name if x['code']==code],
                           elapsed_seconds=round(time.monotonic()-started,2))
                if not exact:
                    row['failure_reason']='code_query_did_not_return_exact_code' if not code_match else 'adapter_candidate_without_exact_raw_code'
                elif not code_match:
                    row['failure_reason']='raw_source_returned_code_but_adapter_filtered_it'
                elif not row['code_search_success']:
                    row['failure_reason']='adapter_market_or_exchange_identity_mismatch'
                elif not name_match:
                    row['failure_reason']='company_name_query_did_not_return_sample_code'
                elif not row['name_search_success']:
                    row['failure_reason']='company_name_candidate_market_or_exchange_mismatch'
                else: row['failure_reason']=''
            except Exception as exc:
                row.update(error_type=type(exc).__name__,error=str(exc),failure_reason='request_or_parse_error')
            finally:
                adapter._request=original_request
            results.append(row);done+=1
            if done%5==0:
                print(f'checked {done}/{sum(map(len,SAMPLES.values()))}',flush=True)
    output={'method':'one throttled CNINFO topSearch request per code and source-returned/known company name; no PDFs downloaded',
            'sample_counts':{board:len(items) for board,items in SAMPLES.items()},'results':results}
    dest=Path('.run/a-share-coverage');dest.mkdir(parents=True,exist_ok=True)
    path=dest/'coverage.json';path.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'RESULTS {path}',flush=True)
    for board in SAMPLES:
        group=[r for r in results if r['board']==board]
        print(json.dumps({'board':board,'n':len(group),'code_success':sum(r.get('code_search_success',False) for r in group),
                          'name_success':sum(r.get('name_search_success',False) for r in group),
                          'both_success':sum(r.get('code_search_success',False) and r.get('name_search_success',False) for r in group),
                          'failures':[{'code':r['input_code'],'name':r['listed_name'],'reason':r['failure_reason'],
                                       'raw_code':r.get('raw_code_matches',[]),'raw_name':r.get('raw_name_matches',[])}
                                      for r in group if r.get('failure_reason')]},ensure_ascii=False),flush=True)


if __name__=='__main__':run()
