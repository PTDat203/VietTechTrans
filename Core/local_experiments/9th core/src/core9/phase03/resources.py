"""Sequential same-device measurements; no inference on import."""
from contextlib import contextmanager
import platform
import math
import statistics
import threading
import time

from core9.phase02.tokenization import Seq2SeqCollator
from core9.phase02.validation import generate_details
from .workspace import need


def validate_measurement_summary(report):
    m = report['measurement']; rows = m['measurements']
    limit = report['protocol']['decoding']['max_new_tokens']
    need(rows and all(type(r['seconds']) in (int,float) and math.isfinite(r['seconds']) and r['seconds'] > 0
         and type(r['generated_tokens']) is int and 0 < r['generated_tokens'] <= limit
         and r['cap_hit'] is (r['generated_tokens'] == limit)
         and (r['cap_hit'] or r['eos_found']) for r in rows), 'Số đo benchmark sai token/flags/thời gian')
    durations = sorted(r['seconds'] for r in rows)
    expected = {'median_seconds':statistics.median(durations),
                'p95_seconds':durations[math.ceil(.95*len(durations))-1],
                'generated_tokens_per_second':sum(r['generated_tokens'] for r in rows)/sum(durations)}
    need(all(type(m.get(k)) in (int,float) and math.isfinite(m[k]) and m[k] == value
             for k,value in expected.items()), 'Tổng hợp benchmark khác các phép đo')
    sessions = m['sessions']
    need(sessions and len({s['session']['session_id'] for s in sessions}) == len(sessions)
         and all(type(s['count']) is int and s['count'] > 0 and type(s['seconds']) in (int,float)
                 and math.isfinite(s['seconds']) and s['seconds'] > 0
                 and s['session']['hardware'] == report['hardware']
                 and s['session']['warmup'] == report['method']['warmup'] for s in sessions)
         and sum(s['count'] for s in sessions) == len(rows), 'Phiên benchmark sai coverage/hardware')
    cursor = 0
    for segment in sessions:
        end = cursor+segment['count']
        need(segment['seconds'] == sum(r['seconds'] for r in rows[cursor:end]), 'Tổng thời gian phiên benchmark sai')
        cursor = end
    need(type(m['segmented']) is bool and m['segmented'] is (len(sessions)>1)
         and m['comparison_scope'] == ('segmented-descriptive-only' if len(sessions)>1 else 'single-session'),
         'Phạm vi phiên benchmark sai')


@contextmanager
def sampled_rss():
    import psutil
    stop = threading.Event(); process = psutil.Process()
    values = [process.memory_info().rss]
    def sample():
        while not stop.wait(.01): values.append(process.memory_info().rss)
    thread = threading.Thread(target=sample, daemon=True); thread.start()
    try: yield values
    finally:
        values.append(process.memory_info().rss); stop.set(); thread.join()


def measure(model, tokenizer, examples, p, method, *, generate=generate_details,
            synchronize=None, clock=time.perf_counter, progress=None,checkpoint=None,session=None,memory=None):
    """Timing core also tested with fake clock/generator, never tiny-model inference."""
    need(examples and type(method['warmup']) is int and method['warmup'] >= 1
         and type(method['repeats']) is int and method['repeats'] >= 1, 'Sai phương pháp đo')
    sync = synchronize or (lambda: None)
    collator = Seq2SeqCollator(tokenizer, source_limit=p['source_max_tokens'])
    planned=[(repeat,sample) for repeat in range(method['repeats']) for sample in examples]
    def validate(index,payload,folder):
        repeat,sample=planned[index];r=payload['measurement']
        need(set(payload) == {'measurement','session','memory'}
             and r['repeat'] == repeat and type(r['repeat']) is int and r['sample_id'] == sample['sample_id']
             and type(r['seconds']) in (int,float) and r['seconds'] > 0
             and type(r['source_tokens']) is int and r['source_tokens'] == len(collator._source(sample)['input_ids'])
             and type(r['generated_tokens']) is int and 0 < r['generated_tokens'] <= p['decoding']['max_new_tokens']
             and type(r['cap_hit']) is bool and type(r['eos_found']) is bool
             and r['cap_hit'] is (r['generated_tokens'] == p['decoding']['max_new_tokens'])
             and (r['eos_found'] or r['cap_hit'])
             and payload['session']['hardware'] == session['hardware']
             and type(payload['session']['warmup']) is int and payload['session']['warmup'] == method['warmup'],
             'Checkpoint benchmark khác sample/protocol/hardware')
        need(set(payload['memory']) == {'ram_peak_sampled_bytes','cuda_peak_allocated_bytes','cuda_peak_reserved_bytes'}
             and all(type(v) is int and v >= 0 for v in payload['memory'].values()), 'Bộ nhớ checkpoint sai kiểu')
    if checkpoint:
        need(session is not None and memory is not None,'Cần metadata phiên đo và memory sampler')
        checkpoint.bind_units([str(repeat)+'/'+s['sample_id'] for repeat,s in planned],validate)
        checkpoint.boundary()
    payloads=[r['payload'] for r in checkpoint.records] if checkpoint else []
    rows=[r['measurement'] for r in payloads]
    if len(rows) < len(planned):
        for _ in range(method['warmup']): generate(model,tokenizer,collator,examples[0],p['decoding'])
        sync()
        if checkpoint:checkpoint.boundary()
    for repeat,sample in planned[len(rows):]:
            if checkpoint:checkpoint.boundary()
            source_tokens = len(collator._source(sample)['input_ids'])
            sync(); before = clock()
            details = generate(model,tokenizer,collator,sample,p['decoding'])
            sync(); elapsed = clock() - before
            need(elapsed > 0, 'Clock không tăng')
            row={'sample_id':sample['sample_id'],'repeat':repeat,'seconds':elapsed,
                 'source_tokens':source_tokens,**{k:details[k] for k in ('generated_tokens','cap_hit','eos_found')}}
            if checkpoint:
                payload={'measurement':row,'session':session,'memory':memory()}
                checkpoint.commit(payload);payloads.append(payload)
            rows.append(row)
            if progress: progress(len(rows),len(examples)*method['repeats'],sample['sample_id'])
            if checkpoint:checkpoint.boundary()
    durations = sorted(r['seconds'] for r in rows)
    segments={}
    for payload in payloads:
        s=payload['session'];sid=s['session_id']
        if sid in segments:need(segments[sid]['session'] == s,'Metadata phiên đo thay đổi')
        bucket=segments.setdefault(sid,{'session':s,'count':0,'seconds':0})
        bucket['count']+=1;bucket['seconds']+=payload['measurement']['seconds']
    return {'measurements':rows,'median_seconds':statistics.median(durations),
            'p95_seconds':durations[math.ceil(.95*len(durations))-1],
            'generated_tokens_per_second':sum(r['generated_tokens'] for r in rows)/sum(durations),
            'measurement_scope':'batch1 tokenize+H2D+generate+decode; CUDA synchronized; excludes load/warmup/pause/checkpoint/glossary',
            'sessions':list(segments.values()),'segmented':len(segments)>1,
            'comparison_scope':'segmented-descriptive-only' if len(segments)>1 else 'single-session'}


def device_info(device):
    import torch
    return {'platform':platform.platform(),'processor':platform.processor(),
            'device':str(device),'gpu':torch.cuda.get_device_name(device),
            'torch':torch.__version__,'cuda':torch.version.cuda,
            'threads':torch.get_num_threads(),'tf32_matmul':torch.backends.cuda.matmul.allow_tf32,
            'tf32_cudnn':torch.backends.cudnn.allow_tf32}
