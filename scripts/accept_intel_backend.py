"""Explicit small live acceptance, real HTTP server and external sources.

No mock responses. Saves private evidence, uses a new SQLite file each run,
never connects to a deployed server. Default: 10 Maotai PDFs, 1 other stock PDF,
one previously validated public JuFlow article (no image downloads).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / 'research' / 'course_acceptance' / 'private'


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def worker(port, folder):
    sys.path.insert(0, str(ROOT))
    os.environ['A_SHARE_INTEL_DB'] = str(folder / 'acceptance.sqlite3')
    from backend.app.main import app
    from backend.app.intel.api import service
    from backend.app.intel.adapter import CNINFOAdapter
    from backend.app.intel.juflow_adapter import JuFlowPageAdapter
    import uvicorn
    seq = [0]

    def audit(kind, data, detail):
        seq[0] += 1
        stem = f'{seq[0]:03}_{kind}'
        suffix = '.pdf' if kind == 'pdf' else '.body'
        (folder / (stem + suffix)).write_bytes(data)
        event = dict(kind=kind, captured_at=datetime.now(timezone.utc).isoformat(),
                     body_file=stem+suffix, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), **detail)
        with (folder / 'external_calls.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(event, ensure_ascii=False)+'\n')

    class AuditedCNINFO(CNINFOAdapter):
        @classmethod
        def _request(cls, url, form):
            body = super()._request(url, form)
            audit('cninfo_json', body, {'url': url, 'form': form, 'http_status': 200})
            return body

        def download_pdf(self, relative_url):
            data = super().download_pdf(relative_url)
            audit('pdf', data, {'url': self.article_url(relative_url), 'http_status': 200})
            return data

    service.adapter = AuditedCNINFO()
    read = JuFlowPageAdapter._read
    async def audited_read(self, client, url):
        text = await read(self, client, url)
        audit('juflow_page', text.encode('utf-8'), {'url': url, 'http_status': 200, 'representation': 'UTF-8 decoded response re-encoded'})
        return text
    JuFlowPageAdapter._read = audited_read
    uvicorn.run(app, host='127.0.0.1', port=port, log_level='warning')


def live():
    folder = PRIVATE / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder.mkdir(parents=True)
    protected = [ROOT/'research/a_share_intel/samples/live_validation_final.sqlite3', ROOT/'research/juflow/private/dataset.jsonl']
    before = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in protected}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    log = (folder / 'server.log').open('w', encoding='utf-8')
    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--worker', str(port), str(folder)], cwd=ROOT, stdout=log, stderr=log)
    evidence = {'folder': str(folder.relative_to(ROOT)), 'requests': [], 'checks': {}, 'passed': False}
    base = f'http://127.0.0.1:{port}'

    def call(name, path, payload=None):
        request = Request(base+path, data=json.dumps(payload).encode() if payload is not None else None,
                          headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
        started = time.monotonic()
        try:
            with urlopen(request, timeout=240) as response:
                data = json.load(response)
                record = {'name': name, 'path': path, 'body': payload, 'http_status': response.status,
                          'elapsed_seconds': round(time.monotonic()-started, 2), 'response': data}
        except Exception as exc:
            detail = exc.read().decode('utf-8', 'replace') if hasattr(exc, 'read') else ''
            record = {'name': name, 'path': path, 'body': payload, 'error': type(exc).__name__, 'detail': detail}
            evidence['requests'].append(record)
            raise
        evidence['requests'].append(record)
        save(folder / 'http_evidence.json', evidence)
        print(name, 'HTTP', record['http_status'], 'seconds', record['elapsed_seconds'], flush=True)
        return data

    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError('Local server exited')
            try:
                with urlopen(base+'/api/v1/health', timeout=1):
                    break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError('Local server did not start')
        first = call('first_fetch', '/api/intel/fetch', {'query': 'SH600519', 'limit': 10})
        second = call('second_fetch', '/api/intel/fetch', {'query': '600519.SH', 'limit': 10})
        print('BATCHES', [{k: result[k] for k in ['total', 'new', 'duplicate', 'failed']} for result in [first, second]], flush=True)
        rows = call('code_query', '/api/intel?'+urlencode({'query':'600519', 'limit':100}))
        by_name = call('name_query', '/api/intel?'+urlencode({'query':'贵州茅台', 'limit':100}))
        keyword = call('keyword_query', '/api/intel?'+urlencode({'query':'利润分配'}))
        alias = call('alias_query', '/api/intel?query=SH600519')
        labels = call('label_query', '/api/intel?scope=stock&target=600519.SH')
        other = call('dynamic_other_stock', '/api/intel/fetch', {'query':'五粮液','limit':1})
        other_query = call('other_stock_query', '/api/intel?query=000858')
        social = call('juflow_public_article', '/api/intel/fetch', {'source':'juflow','url':'https://youzhiyouxing.cn/n/materials/2153'})
        social_query = call('juflow_query', '/api/intel?'+urlencode({'source':'有知有行'}))
        health = call('mock_health', '/api/v1/health')
        quote = call('mock_quote', '/api/v1/stocks/AAPL/quote')
        history = call('mock_history', '/api/v1/stocks/AAPL/history?range=1D')
        first_ids = {item['announcement_id'] for item in first['items']}
        second_ids = {item['announcement_id'] for item in second['items']}
        evidence['checks'] = {
            'at_least_10_real_rows_with_raw_and_clean': rows['total'] >= 10 and sum(bool(x['raw_content'] and x['clean_content']) for x in rows['items']) >= 10,
            'all_10_successfully_extracted': first['failed'] == 0 and first['total'] == 10,
            'same_upstream_batch': first_ids == second_ids,
            'second_new_zero': second['new'] == 0 and second['duplicate'] == 10,
            'code_alias_name_query': alias['total'] == by_name['total'] == rows['total'],
            'keyword_query': keyword['total'] > 0,
            'stock_labels': labels['total'] == rows['total'],
            'dynamic_other_stock': other['stock_code'] == '000858' and other_query['total'] >= 1,
            'real_juflow_raw_html_and_clean_text': social['failed'] == 0 and any('<' in x['raw_content'] and '<p>' not in x['clean_content'] for x in social_query['items']),
            'mock_unchanged': health['data_source'] == 'mock' and quote['is_mock'] and history['points'][-1]['close'] == quote['price'],
            'protected_samples_unchanged': before == {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in protected},
        }
        evidence['passed'] = all(evidence['checks'].values())
    except Exception as exc:
        evidence['exception'] = f'{type(exc).__name__}: {exc}'
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        log.close()
        save(folder / 'http_evidence.json', evidence)
        print('RESULT', json.dumps(evidence['checks'], ensure_ascii=False), flush=True)
        print('PRIVATE EVIDENCE', str(folder), flush=True)
    if not evidence['passed']:
        raise SystemExit('Acceptance incomplete or failed; inspect private evidence, do not claim a pass.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', nargs=2, metavar=('PORT','PRIVATE_DIR'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(int(args.worker[0]), Path(args.worker[1]))
    else:
        live()
