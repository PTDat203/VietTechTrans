"""One explicitly requested Phase3 stage per invocation. No training or fallback."""
from pathlib import Path
import gc
import time
import uuid
import sys
import os
from importlib.metadata import version

from core9.phase01.storage import canonical, digest, atomic_document
from .handoff import verify_handoff
from .workspace import Phase3Workspace, file_hash, json_file, need, publish, safe_path
from .model_io import check_snapshot, create_candidate, load_candidate, load_local_cpu, verify_candidate
from .evaluation import evaluate, protocol, read_examples, read_predictions
from .checkpoint import LONG_STAGES,StageCheckpoint,request_pause
from .code_transition import binding_matches,register,REGISTRATION


COMMANDS = ('ready','create-a','verify-a','validation','benchmark-teacher','benchmark-a',
            'lookup','review-prepare','freeze','test','handoff-prepare','handoff','status','pause','resume')


def validate_config(config):
    from .transfer import A_LAYERS
    need(set(config) == {'schema_version','run_id','teacher_handoff','candidate','mapping','device','benchmark','glossary'}, 'Sai config Phase3')
    need(type(config['schema_version']) is int and config['schema_version'] == 1
         and config['candidate'] == 'A-10-10'
         and config['mapping'] == {'encoder':list(A_LAYERS),'decoder':list(A_LAYERS)}
         and all(type(i) is int for side in config['mapping'].values() for i in side), 'Sai cấu trúc/mapping A')
    need(config['device'] == 'cuda:0', 'Runner hiện hỗ trợ cuda:0, không fallback/đổi precision')
    m = config['benchmark']
    need(set(m) == {'warmup','repeats'} and all(type(v) is int and v > 0 for v in m.values()), 'Sai phương pháp benchmark')
    g = config['glossary']
    need(set(g) == {'session_ref','binding_ref','binding_sha256'}, 'Sai pin glossary')
    return config


class Phase3Runner:
    def __init__(self, root, config):
        self.config = validate_config(config)
        self.ws = Phase3Workspace(root, config['run_id'])
        self.root = self.ws.project_root

    def handoff(self):
        return verify_handoff(self.root, self.config['teacher_handoff'])

    def code_pins(self):
        # Include reused Phase1/2 reader, metrics, tokenization and path guards.
        source = Path(__file__).resolve().parents[1]
        return {'src/core9/'+p.relative_to(source).as_posix():file_hash(p)
                for p in sorted(source.rglob('*.py'))}

    def binding(self, h):
        return {'run_id':self.ws.run_id,'config_sha256':digest(self.config),
                'source_handoff':h['handoff_pin'],'candidate':self.ws.pin('candidate/manifest.json'),
                'code_sha256':digest(self.code_pins()),'synthetic':self.ws.synthetic}

    def checked_report(self, ref, kind, h):
        r = self.ws.pinned(self.ws.pin(ref))
        need(r.get('kind') == kind and binding_matches(self.ws,self.binding(h),r.get('binding'),ref),
             'Báo cáo sai run/config/code/model: ' + ref)
        return r

    def copy_gate(self, h):
        check_snapshot(self.ws,h)
        r = self.checked_report('verification/report.json','phase03-official-copy-verification',h)
        need(r['teacher_handoff_verified'] is True and r['copy_verification']['technical_verified'] is True,
             'Chưa kiểm source→snapshot chính thức')

    def review_samples(self, h, examples):
        from core9.phase02.backend import require_review_ids
        ids = require_review_ids(self.root,h['handoff']['teacher_config'],examples)['sample_ids']
        rows = {s['sample_id']:s for s in examples}
        return [rows[i] for i in ids]

    def progress(self, stage):
        def update(done,total,sample_id):
            atomic_document(self.ws.path('progress.json'),{'stage':stage,'done':done,'total':total,'sample_id':sample_id})
            print(f'[{stage}] {done}/{total} {sample_id}',flush=True)
        return update

    def load_gpu(self, h, teacher=False):
        import torch
        from transformers import AutoTokenizer
        need(torch.version.cuda is not None and torch.cuda.is_available(), 'Cần CUDA, không fallback CPU')
        device = torch.device(self.config['device']); torch.cuda.set_device(device)
        torch.random.default_generator.manual_seed(42); torch.cuda.manual_seed_all(42)
        folder = h['model_folder'] if teacher else self.ws.path('candidate')
        model = load_local_cpu(folder) if teacher else load_candidate(self.ws,h)
        dtype_before = {k:t.dtype for k,t in model.state_dict().items()}
        model.to(device=device)  # No dtype argument: retain mixed F16/F32.
        need(dtype_before == {k:t.dtype for k,t in model.state_dict().items()}, 'Di chuyển GPU làm đổi dtype')
        tokenizer = AutoTokenizer.from_pretrained(folder,local_files_only=True,trust_remote_code=False)
        need(tokenizer.pad_token_id == model.config.pad_token_id and tokenizer.eos_token_id == model.config.eos_token_id
             and len(tokenizer) <= model.config.vocab_size, 'Tokenizer/model không tương thích')
        tokenizer.padding_side = 'right'; model.requires_grad_(False); model.eval()
        return model,tokenizer

    def validation_gate(self,h):
        r = self.checked_report('validation/report.json','phase03-validation',h)
        # split is recorded separately, leaving the immutable binding equal across stages.
        need(r['split'] == 'validation' and r['protocol'] == protocol(h,'validation')
             and r['examples_sha256'] == h['validation_report']['identity']['examples_sha256']
             and r['count'] == h['validation_report']['count'], 'Validation sai protocol/coverage')
        read_predictions(self.ws.path('validation'),r,examples=read_examples(self.root,h,'validation'))
        self.comparison_gate('validation',h,r)
        return r

    def comparison_gate(self,split,h,report):
        r = self.checked_report(split+'/comparison.json','phase03-metric-comparison',h)
        teacher = h['validation_report'] if split == 'validation' else h['test_reports']['merged']
        need(r['student'] == report['metrics'] and r['teacher'] == teacher['metrics']
             and r['delta_student_minus_teacher'] == metric_delta(report['metrics'],teacher['metrics'])
             and r['teacher_source'] == h['handoff_pin'] and r['exact_output_gate'] is False
             and r['history'] == h['history'] and r['thresholds'] is None, 'Comparison khác report/provenance')
        return r

    def frozen(self,h):
        f = self.checked_report('release/freeze.json','phase03-freeze',h)
        self.copy_gate(h); self.validation_gate(h)
        for name,pin in f['evidence'].items():
            need(self.ws.pin(pin['ref']) == pin, 'Bằng chứng đã đổi sau freeze: ' + name)
        need(f['protocols'] == {s:protocol(h,s) for s in ('validation','test')}
             and f['history']['phase02_test_already_open'] is True
             and f['history']['test_used_for_phase03_selection'] is False, 'Freeze sai history/protocol')
        return f

    def checkpoint_identity(self,h,stage):
        import torch
        return {'run_id':self.ws.run_id,'config_sha256':digest(self.config),'code_sha256':digest(self.code_pins()),
                'source_handoff':h['handoff_pin'],'source_manifest':h['handoff']['model_manifest'],
                'candidate':None if stage == 'create-a' else self.ws.pin('candidate/manifest.json'),
                'mapping':self.config['mapping'],'synthetic':self.ws.synthetic,
                'tokenizer':{k:v for k,v in h['artifact']['files'].items()
                             if k.startswith(('tokenizer','special_tokens','added_tokens','spiece','generation_config'))},
                'protocol':protocol(h,'test' if stage == 'test' else 'validation'),
                'membership':h['test_freeze']['examples_sha256'] if stage == 'test' else h['validation_report']['identity']['examples_sha256'],
                'freeze':self.ws.pin('release/freeze.json') if stage == 'test' else None,
                'benchmark':self.config['benchmark'],'device':self.config['device'],
                'runtime':{'python':sys.version,'threads':torch.get_num_threads(),
                           'cuda_visible_devices':os.environ.get('CUDA_VISIBLE_DEVICES'),
                           'tf32_matmul':torch.backends.cuda.matmul.allow_tf32,'tf32_cudnn':torch.backends.cudnn.allow_tf32,
                           'packages':{n:version(n) for n in ('torch','transformers','safetensors','sacrebleu','tokenizers')}}}

    def run(self, stage, *, execute=False, review_ref=None, decision_ref=None,resume=False,target_stage=None,code_transition=None):
        need(stage in COMMANDS, 'Stage không được hỗ trợ')
        if code_transition is not None:
            need((stage=='resume' and target_stage=='validation') or (stage=='validation' and resume),
                 'Chỉ dùng audit sửa loader khi resume validation')
        if stage in ('pause','resume'):
            need(execute is True and target_stage in LONG_STAGES,'Cần --execute và --stage hỗ trợ checkpoint')
            if stage == 'pause':
                session=json_file(self.ws.path('checkpoints/'+target_stage+'/session.json'))
                need(session['identity']['config_sha256'] == digest(self.config),'Config khác session đang chạy')
                return request_pause(self.ws,target_stage)
            return self.run(target_stage,execute=True,resume=True,code_transition=code_transition)
        if stage == 'status':
            need(not self.ws.path('.writer').exists(),'Writer đang chạy; không đọc snapshot trạng thái')
            return {'run_id':self.ws.run_id,'status':json_file(self.ws.path('status.json')) if self.ws.path('status.json').exists() else None,
                    'artifacts':[ref for ref in ('candidate/manifest.json','verification/report.json','validation/report.json',
                        'benchmark-teacher/report.json','benchmark-a/report.json','lookup/report.json','release/freeze.json',
                        'test/report.json','handoff/phase04-handoff.json') if self.ws.path(ref).exists()]}
        need(stage == 'ready' or execute is True,'Cần --execute; chưa đọc teacher/model/corpus')
        output = {'create-a':'candidate','verify-a':'verification','freeze':'release','handoff':'handoff',
                  'review-prepare':'review','handoff-prepare':'handoff-review'}.get(stage,stage)
        if stage != 'ready' and not resume: need(not self.ws.path(output).exists(),'Mốc đã có output; không ghi đè/chạy lại: '+output)
        h = self.handoff()
        if stage == 'ready':
            return {'kind':'phase03-ready','teacher_handoff_verified':True,'model_loaded':False,
                    'corpus_opened':False,'source_handoff':h['handoff_pin'],
                    'audited_files':h['audited_files'],'history':h['history']}
        with self.ws.writer(stage):
            if code_transition is not None:
                need(stage=='validation' and resume,'Chỉ đăng ký sửa loader khi resume validation trước output0')
                register(self.ws,code_transition,self.binding(h))
            if stage in LONG_STAGES:
                if stage == 'verify-a':check_snapshot(self.ws,h)
                elif stage != 'create-a':self.copy_gate(h)
                if stage == 'test':self.frozen(h)
                cp=StageCheckpoint(self.ws,stage,self.checkpoint_identity(h,stage),resume=resume)
                try:
                    if cp.recover_publication(output):
                        return self.ws.pin(output+('/manifest.json' if stage == 'create-a' else '/report.json'))
                    cp.state('running');cp.boundary()
                    return self.run_long(stage,h,cp)
                except KeyboardInterrupt:cp.suspend('keyboard-interrupt')
            self.copy_gate(h)
            if stage == 'lookup': return self.lookup_stage(h)
            if stage == 'review-prepare': return self.review_prepare(h)
            if stage == 'freeze': return self.freeze(h,review_ref)
            if stage == 'handoff-prepare':
                self.frozen(h)
                test = self.test_gate(h)
                with self.ws.folder('handoff-review') as folder:
                    (folder/'decision-template.json').write_bytes(canonical({'schema_version':1,'decision':None,
                           'test_report':self.ws.pin('test/report.json'),'reason':'','limitations':''}))
                return self.ws.pin('handoff-review/decision-template.json')
            if stage == 'handoff': return self.export(h,decision_ref)
        raise AssertionError(stage)

    def run_long(self,stage,h,checkpoint):
        from .resumable_transfer import create_a,verify_a
        if stage == 'create-a':return create_a(self.ws,h,checkpoint,self.progress(stage))
        if stage == 'verify-a':return verify_a(self.ws,h,checkpoint,self.binding(h),self.progress(stage))
        if stage.startswith('benchmark-'):return self.benchmark(stage,h,checkpoint)
        examples=read_examples(self.root,h,stage)
        model,tokenizer=self.load_gpu(h)
        def comparison(folder,r):
            teacher=h['validation_report'] if stage == 'validation' else h['test_reports']['merged']
            publish(folder/'comparison.json',{'schema_version':1,'kind':'phase03-metric-comparison',
                    'binding':self.binding(h),'student':r['metrics'],'teacher':teacher['metrics'],
                    'delta_student_minus_teacher':metric_delta(r['metrics'],teacher['metrics']),
                    'teacher_source':h['handoff_pin'],'exact_output_gate':False,'history':h['history'],'thresholds':None})
        try:
            evaluate(model,tokenizer,examples,folder=None,binding=self.binding(h),split=stage,
                     evaluation_protocol=protocol(h,stage),progress=self.progress(stage),checkpoint=checkpoint,
                     on_report=comparison,freeze=self.ws.pin('release/freeze.json') if stage == 'test' else None)
        finally:
            del model,tokenizer;gc.collect()
            import torch
            torch.cuda.empty_cache()
        return self.ws.pin(stage+'/report.json')

    def benchmark(self,stage,h,checkpoint):
        from .resources import measure,sampled_rss,device_info
        import torch
        self.validation_gate(h)
        examples = self.review_samples(h,read_examples(self.root,h,'validation'))
        teacher = stage == 'benchmark-teacher'
        with sampled_rss() as rss:
            before = time.perf_counter()
            model,tokenizer = self.load_gpu(h,teacher=teacher)
            try:
                device = next(model.parameters()).device; torch.cuda.synchronize(device)
                load_seconds = time.perf_counter()-before
                # Peak includes resident model; warmup allocations retained and reported.
                torch.cuda.reset_peak_memory_stats(device)
                hardware=device_info(device)
                session={'session_id':uuid.uuid4().hex,'hardware':hardware,'load_seconds':load_seconds,
                         'warmup':self.config['benchmark']['warmup']}
                def memory():
                    return {'ram_peak_sampled_bytes':max(rss),'cuda_peak_allocated_bytes':torch.cuda.max_memory_allocated(device),
                            'cuda_peak_reserved_bytes':torch.cuda.max_memory_reserved(device)}
                result = measure(model,tokenizer,examples,protocol(h,'validation'),self.config['benchmark'],
                                 synchronize=lambda:torch.cuda.synchronize(device),progress=self.progress(stage),
                                 checkpoint=checkpoint,session=session,memory=memory)
                peaks={key:max(r['payload']['memory'][key] for r in checkpoint.records) for key in memory()}
                r = {'schema_version':1,'kind':'phase03-resource-report','binding':self.binding(h),
                     'model':'teacher' if teacher else 'A-10-10','method':self.config['benchmark'],
                     'protocol':protocol(h,'validation'),'sample_ids':[s['sample_id'] for s in examples],
                     'hardware':hardware,'load_seconds':result['sessions'][0]['session']['load_seconds'],
                     'publication_process_load_seconds':load_seconds,'ram_peak_sampled_bytes':peaks['ram_peak_sampled_bytes'],
                     'load_scope':'CPU decode+validation+GPU move+tokenizer; A includes snapshot inventory checks; diagnostic, not isolated disk latency',
                     'ram_scope':'max across recorded sessions, RSS sampled every10ms from load through committed timed units; may miss peaks',
                     'cuda_peak_allocated_bytes':peaks['cuda_peak_allocated_bytes'],
                     'cuda_peak_reserved_bytes':peaks['cuda_peak_reserved_bytes'],
                     'unique_parameters':sum(p.numel() for p in model.parameters()),
                     'weights_file_bytes':(h['model_folder'] if teacher else self.ws.path('candidate')).joinpath('model.safetensors').stat().st_size,
                     'measurement':result,'thresholds':None}
                checkpoint.finish(stage,lambda folder:publish(folder/'report.json',r))
            finally:
                del model,tokenizer; gc.collect(); torch.cuda.empty_cache()
        return self.ws.pin(stage+'/report.json')

    def lookup_stage(self,h):
        from core9.phase01.glossary_reader import read_glossary
        from .lookup import lookup
        r = self.validation_gate(h)
        g = self.config['glossary']
        need(file_hash(safe_path(self.root,g['binding_ref'])) == g['binding_sha256'],'Glossary binding đổi pin')
        package = read_glossary(self.root,session_ref=g['session_ref'],binding_ref=g['binding_ref'])
        examples = read_predictions(self.ws.path('validation'),r)
        selected = {s['sample_id'] for s in self.review_samples(h,read_examples(self.root,h,'validation'))}
        start = time.perf_counter()
        rows = [{'sample_id':p['sample_id'],**lookup(p['prediction'],'vi' if p['direction']=='en_to_vi' else 'en',package['entries'])}
                for p in examples if p['sample_id'] in selected]
        elapsed = time.perf_counter()-start
        with self.ws.folder('lookup') as folder:
            publish(folder/'package.json',{'schema_version':1,'kind':'phase03-glossary-bundle',**package})
            (folder/'matches.jsonl').write_bytes(b''.join(canonical(row)+b'\n' for row in rows))
            publish(folder/'report.json',{'schema_version':1,'kind':'phase03-lookup-report','binding':self.binding(h),
                    'count':len(rows),'package_source':{'ref':package['package_ref'],'sha256':package['package_file_sha256']},
                    'package_file_sha256':file_hash(folder/'package.json'),'matches_sha256':file_hash(folder/'matches.jsonl'),
                    'package_complete':package['complete'],'meaning_review_complete':False,
                    'lookup_seconds':elapsed,'text_B_unchanged':True,'disambiguation':False})
        return self.ws.pin('lookup/report.json')

    def review_prepare(self,h):
        r = self.validation_gate(h)
        own = {p['sample_id']:p for p in read_predictions(self.ws.path('validation'),r)}
        # Teacher report source is explicitly pinned by comparison, not this release folder.
        comparison = json_file(safe_path(self.root,h['run_ref']+'/'+h['handoff']['merge_comparison']['ref']))
        teacher_folder = safe_path(self.root,h['run_ref']+'/'+Path(comparison['merged_validation']['ref']).parent.as_posix())
        teacher = {p['sample_id']:p for p in read_predictions(teacher_folder,h['validation_report'])}
        samples = self.review_samples(h,read_examples(self.root,h,'validation'))
        with self.ws.folder('review') as folder:
            rows = [{'sample_id':s['sample_id'],'source':s['source'],'reference':own[s['sample_id']]['reference'],
                     'teacher':teacher[s['sample_id']]['prediction'],'student':own[s['sample_id']]['prediction'],
                     'student_cap_hit':own[s['sample_id']]['cap_hit']} for s in samples]
            publish(folder/'samples.json',{'schema_version':1,'kind':'phase03-review-samples','binding':self.binding(h),'items':rows})
            # This draft is never accepted by freeze until owner supplies a separate complete decision.
            draft = {'schema_version':1,'decision':None,'reason':'',
                     'samples':{'ref':'review/samples.json','sha256':file_hash(folder/'samples.json')},
                     'phase02_test_already_open':True,'test_not_used_for_phase03_selection':True,
                     'accept_partial_unreviewed_glossary':False,
                     'items':[{'sample_id':s['sample_id'],'rating':None,'note':''} for s in samples]}
            (folder/'decision-template.json').write_bytes(canonical(draft))
        return self.ws.pin('review/samples.json')

    def freeze(self,h,review_ref):
        self.validation_gate(h)
        evidence = {name:self.ws.pin(ref) for name,ref in {
            'verification':'verification/report.json','validation':'validation/report.json',
            'comparison':'validation/comparison.json','teacher_resources':'benchmark-teacher/report.json',
            'student_resources':'benchmark-a/report.json','lookup':'lookup/report.json',
            'glossary':'lookup/package.json','matches':'lookup/matches.jsonl','samples':'review/samples.json'}.items()}
        if self.ws.path(REGISTRATION).exists():evidence['loader_code_transition']=self.ws.pin(REGISTRATION)
        teacher = self.checked_report(evidence['teacher_resources']['ref'],'phase03-resource-report',h)
        student = self.checked_report(evidence['student_resources']['ref'],'phase03-resource-report',h)
        for report in (teacher,student):
            self.resource_gate(report,h)
        need(teacher['model'] == 'teacher' and student['model'] == 'A-10-10'
             and all(teacher[k] == student[k] for k in ('method','protocol','sample_ids','hardware')), 'Benchmark hai bên khác điều kiện')
        lookup = self.checked_report('lookup/report.json','phase03-lookup-report',h)
        need(file_hash(self.ws.path('lookup/package.json')) == lookup['package_file_sha256']
             and file_hash(self.ws.path('lookup/matches.jsonl')) == lookup['matches_sha256'], 'Lookup bundle đổi')
        samples = self.checked_report('review/samples.json','phase03-review-samples',h)
        need(review_ref is not None,'Cần review quyết định của chủ dự án')
        review_path = self.ws.path(review_ref); review = json_file(review_path,checked=False)
        need(set(review) == {'schema_version','decision','reason','samples','phase02_test_already_open',
                            'test_not_used_for_phase03_selection','accept_partial_unreviewed_glossary','items'}
             and type(review['schema_version']) is int and review['schema_version'] == 1
             and review['decision'] == 'use-A-10-10' and isinstance(review['reason'],str) and review['reason'].strip()
             and review['samples'] == evidence['samples'] and review['phase02_test_already_open'] is True
             and review['test_not_used_for_phase03_selection'] is True, 'Review chưa đầy đủ/sai nguồn/decision')
        ids = [s['sample_id'] for s in samples['items']]
        need([s['sample_id'] for s in review['items']] == ids and all(set(i) == {'sample_id','rating','note'}
             and i['rating'] in ('acceptable','problem') and isinstance(i['note'],str)
             and (i['rating'] != 'problem' or i['note'].strip()) for i in review['items']), 'Review thiếu mẫu/rating/note')
        need(lookup['package_complete'] is True and lookup['meaning_review_complete'] is True
             or review['accept_partial_unreviewed_glossary'] is True, 'Cần ghi nhận glossary tạm/chưa duyệt nghĩa')
        with self.ws.folder('release') as folder:
            (folder/'review.json').write_bytes(review_path.read_bytes())
            evidence['review'] = {'ref':'release/review.json','sha256':file_hash(folder/'review.json')}
            publish(folder/'freeze.json',{'schema_version':1,'kind':'phase03-freeze','binding':self.binding(h),
                    'evidence':evidence,'protocols':{s:protocol(h,s) for s in ('validation','test')},
                    'history':h['history'],'thresholds':None,'code_files':self.code_pins(),
                    'config':self.config,'test_evaluated':False,
                    'resource_comparison_scope':'segmented-descriptive-only' if any(
                        r['measurement']['segmented'] for r in (teacher,student)) else 'single-session-per-model'})
        return self.ws.pin('release/freeze.json')

    def test_gate(self,h):
        test = self.checked_report('test/report.json','phase03-test',h)
        need(test['split'] == 'test' and test['protocol'] == protocol(h,'test')
             and test['examples_sha256'] == h['test_freeze']['examples_sha256']
             and test['count'] == h['test_freeze']['directed_examples']
             and test['freeze'] == self.ws.pin('release/freeze.json'), 'Test chưa đủ/source/freeze sai')
        read_predictions(self.ws.path('test'),test,examples=read_examples(self.root,h,'test'))
        self.comparison_gate('test',h,test)
        return test

    def resource_gate(self,r,h):
        from .resources import validate_measurement_summary
        samples = self.review_samples(h,read_examples(self.root,h,'validation'))
        ids = [s['sample_id'] for s in samples]
        need(r['method'] == self.config['benchmark'] and r['protocol'] == protocol(h,'validation')
             and r['sample_ids'] == ids, 'Resource report sai method/protocol/membership')
        rows = r['measurement']['measurements']
        need([(x['repeat'],x['sample_id']) for x in rows] ==
             [(repeat,sid) for repeat in range(self.config['benchmark']['repeats']) for sid in ids]
             and all(type(x['repeat']) is int and x['seconds'] > 0 and type(x['source_tokens']) is int
                     and x['source_tokens'] > 0 and type(x['generated_tokens']) is int and x['generated_tokens'] > 0
                     and type(x['cap_hit']) is bool and type(x['eos_found']) is bool for x in rows),
             'Resource report thiếu/trùng mẫu hoặc số đo không hợp lệ')
        need(self.ws.synthetic or r['hardware']['device'] == self.config['device'], 'Resource report sai thiết bị')
        validate_measurement_summary(r)

    def export(self,h,decision_ref):
        self.frozen(h)
        self.test_gate(h)
        need(decision_ref is not None,'Cần quyết định bàn giao sau test của chủ dự án')
        path = self.ws.path(decision_ref); d = json_file(path,checked=False)
        need(set(d) == {'schema_version','decision','test_report','reason','limitations'}
             and type(d['schema_version']) is int and d['schema_version'] == 1 and d['decision'] == 'handoff-A-10-10'
             and d['test_report'] == self.ws.pin('test/report.json')
             and all(isinstance(d[k],str) and d[k].strip() for k in ('reason','limitations')), 'Quyết định bàn giao thiếu binding/lý do/giới hạn')
        with self.ws.folder('handoff') as folder:
            (folder/'decision.json').write_bytes(path.read_bytes())
            publish(folder/'phase04-handoff.json',{'schema_version':1,'kind':'phase04-student-handoff','binding':self.binding(h),
                    'model_ref':self.ws.root.relative_to(self.root).as_posix()+'/candidate',
                    'freeze':self.ws.pin('release/freeze.json'),'test':self.ws.pin('test/report.json'),
                    'test_comparison':self.ws.pin('test/comparison.json'),
                    'decision':{'ref':'handoff/decision.json','sha256':file_hash(folder/'decision.json')},
                    'glossary':self.ws.pin('lookup/package.json'),'history':h['history'],
                    'glossary_role':'independent-lookup-on-output-B','teacher_generated_training_labels':False,
                    'quality_evaluated':True,'quality_accepted_by_owner':True,'thresholds':None,
                    'portable':False,'limitations':d['limitations']})
        return self.ws.pin('handoff/phase04-handoff.json')


def metric_delta(student,teacher):
    need(set(student) == set(teacher),'Metric hướng khác nhau')
    return {direction:{group:{metric:None if scores[metric] is None or teacher[direction][group][metric] is None
                              else scores[metric]-teacher[direction][group][metric]
                              for metric in ('chrf++','bleu')}
                       for group,scores in groups.items()} for direction,groups in student.items()}
