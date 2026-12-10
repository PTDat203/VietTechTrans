"""Reader export Phase1: đọc split rõ ràng, tách kiểm bàn giao khỏi dùng test."""

from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

from core9.phase01.audit import validate_audit
from core9.phase01.contracts import HoldoutBinding
from core9.phase01.glossary_files import read_finalized_train
from core9.phase01.holdout import group_counts, record_from_dict, validate_holdout
from core9.phase01.holdout_reader import _read_json, _safe_path
from core9.phase01.official_files import COUNT_FIELDS, _spec, read_export_summary
from core9.phase01.storage import PipelineError, checked_document, digest, exact_shape, integer, text
from core9.phase01.text_checks import NORMALIZATION_VERSION, pair_key
from .configuration import GROUPS, DIRECTIONS, sha256, validate_config
from .contracts import validate_test_gate


def _need(value, message):
    if not value:
        raise PipelineError(message)


def _doc(root, ref, prefix):
    return checked_document(_read_json(_safe_path(root, ref, prefix=prefix)))


def read_dataset_manifest(project_root, config):
    """Chỉ metadata manifest; không tự mở bất kỳ split, test hoặc model nào."""
    validate_config(config)
    data=config['dataset'];root=Path(project_root).absolute()
    _need(data['manifest_ref'] is not None, 'Chưa pin dataset manifest')
    path=_safe_path(root,data['manifest_ref'],prefix='exports/phase01')
    import hashlib
    _need(hashlib.sha256(path.read_bytes()).hexdigest()==data['manifest_file_sha256'], 'Manifest byte SHA256 khác pin')
    m=checked_document(_read_json(path))
    _need(digest(m)==data['manifest_sha256'], 'Manifest canonical payload SHA256 khác pin')
    exact_shape(m,('schema_version','project','complete','counts','artifacts','binding','shared_membership'),'dataset manifest')
    _need(type(m['schema_version']) is int and m['schema_version']==1 and m['project']=='core9-phase01' and
          m['complete'] is True and m['shared_membership'] is True, 'Export manifest chưa complete hoặc sai schema/project')
    exact_shape(m['counts'],('train','validation','test'),'actual counts')
    for counts in m['counts'].values():group_counts(counts)
    exact_shape(m['artifacts'],('train','validation','test','audit'),'artifacts')
    for name,entry in m['artifacts'].items():
        exact_shape(entry,('ref','sha256'),'artifact pin')
        _need(entry['ref']==path.parent.relative_to(root).as_posix()+'/'+name+'.json','Artifact ref nằm ngoài gói')
        sha256(entry['sha256'],'artifact payload hash')
    binding=m['binding']
    exact_shape(binding,('holdout','finalized_train','processing_state_sha256'),'dataset binding')
    sha256(binding['processing_state_sha256'],'processing state hash')
    exact_shape(binding['finalized_train'],('train_ref','train_sha256'),'finalized binding')
    _safe_path(root,binding['finalized_train']['train_ref'],prefix='data/train/finalized')
    sha256(binding['finalized_train']['train_sha256'],'finalized hash')
    exact_shape(binding['holdout'],('schema_version','status','membership_ref','membership_sha256','normalization_version'),'holdout binding')
    h=binding['holdout']
    _need(type(h['schema_version']) is int and h['schema_version']==1 and h['status']=='ready' and
          h['normalization_version']==NORMALIZATION_VERSION,'Holdout binding chưa ready hoặc sai normalizer')
    _safe_path(root,h['membership_ref'],prefix='data/holdout')
    sha256(h['membership_sha256'],'holdout hash')
    return m


def _records(root, m, split, purpose):
    """Kiểm một split đã chọn; không đọc split khác hoặc raw/holdout nguồn."""
    entry=m['artifacts'][split]
    value=_doc(root,entry['ref'],'exports/phase01')
    _need(digest(value)==entry['sha256'],'Split payload hash không khớp manifest')
    exact_shape(value,('schema_version','project','split','records','evidence','binding','directions','shared_membership'),'split')
    _need(type(value['schema_version']) is int and value['schema_version']==1 and value['project']=='core9-phase01' and
          value['split']==split and value['binding']==m['binding'] and value['directions']==list(DIRECTIONS) and
          value['shared_membership'] is True,'Split contract/binding/directions không khớp')
    _need(isinstance(value['records'],list) and isinstance(value['evidence'],dict),'Records/evidence sai kiểu')
    counts=Counter();keys=set();ids=set()
    for row in value['records']:
        p=record_from_dict(row);key=pair_key(row)
        _need(key==(p.en,p.vi) and key not in keys and p.pair_id not in ids,'Split không normalized/unique')
        keys.add(key);ids.add(p.pair_id);counts[p.group]+=1
        for ref in (p.source.rights_evidence_ref,p.source.attribution_ref):
            if ref:_need(ref in value['evidence'],'Mất evidence/credit được record tham chiếu')
        if split=='train':
            _need(p.data_type=='ai' and p.permitted_uses==('train',) and p.development_use and
                  p.source.project_ref=='core9-phase01' and p.source.rights_evidence_ref=='manual:'+p.source.source_ref and
                  p.pair_id==f'train-{p.source.source_ref}-{p.source.ordinal}','Train rights/provenance sai contract')
            ev=value['evidence'][p.source.rights_evidence_ref]
            exact_shape(ev,('raw_ref','target','received_from','raw_sha256','intake_entry_sha256','generation_job_ref',
                            'runtime_verified','note'),'manual evidence')
            _need(ev['generation_job_ref'] is None and ev['runtime_verified'] is False,'Không giả job/runtime sinh')
            _need(_spec(ev['raw_ref'],ev['target'],ev['received_from'])==ev['raw_ref'] and
                  ev['target']['batch_id']==p.source.source_ref and ev['target']['group']==p.group and
                  p.source.ordinal<ev['target']['requested_pairs'],'Source target/ordinal không khớp')
            sha256(ev['raw_sha256'],'manual raw hash');text(ev['note'],'manual note')
            if ev['intake_entry_sha256'] is not None:sha256(ev['intake_entry_sha256'],'intake hash')
        else:
            _need(p.data_type=='real' and split in p.permitted_uses and purpose in p.permitted_uses and
                  not(split=='test' and p.development_use),'Holdout purpose/split/development không đủ điều kiện')
            for ref in (p.source.rights_evidence_ref,p.source.attribution_ref):
                if ref:text(value['evidence'][ref],'rights/credit evidence')
    _need({g:counts[g] for g in GROUPS}==m['counts'][split],'Counts không khớp records thực tế')
    return value


def verify_phase01_handoff(project_root, config):
    """Thao tác integrity TƯỜNG MINH trên cả ba split; không trả test text hoặc đánh giá model.

    Không được gọi tự động từ audit/preflight/train/selection. Reader các bước đó
    chỉ đọc split cần dùng và kế thừa báo cáo bàn giao đã pin này.
    """
    root=Path(project_root).absolute();m=read_dataset_manifest(root,config)
    summary=read_export_summary(root,config['dataset']['manifest_ref'])
    h=m['binding']['holdout'];held_path=_safe_path(root,h['membership_ref'],prefix='data/holdout')
    held=validate_holdout(checked_document(_read_json(held_path)),HoldoutBinding(held_path,h['membership_sha256'],NORMALIZATION_VERSION))
    final=m['binding']['finalized_train'];finalized=read_finalized_train(
        _safe_path(root,final['train_ref'],prefix='data/train/finalized'),final['train_sha256'],m['counts']['train'])
    ids=set();keys=set();train=None
    for split in ('train','validation','test'):
        value=_records(root,m,split,held['purpose'])
        if split=='train':
            _need(value['records']==finalized['accepted'],'Train không bằng finalized accepted')
            train=value
        else:_need(value['records']==held[split] and value['evidence']==held['evidence'],'Holdout records/evidence khác lock')
        for p in value['records']:
            key=(p['en'],p['vi'])
            _need(key not in keys and p['pair_id'] not in ids,'Cross-split duplicate')
            keys.add(key);ids.add(p['pair_id'])
    audit=_doc(root,m['artifacts']['audit']['ref'],'exports/phase01')
    _need(audit['binding']==m['binding'] and audit['counts']==m['counts'] and
          audit['scope']['holdout']==m['binding']['holdout'],'Audit binding/counts không khớp')
    by_batch=defaultdict(list)
    for row in train['records']:by_batch[row['source']['source_ref']].append(row)
    order=list(dict.fromkeys(p['source']['source_ref'] for p in train['records']))
    _need(set(order)==set(audit['batches']),'Finalized audit có batch thiếu accepted/không hợp lệ')
    _need([p for bid in order for p in by_batch[bid]]==train['records'],'Accepted batch order không liên tục')
    cumulative=dict.fromkeys(GROUPS,0)
    for bid in order:
        job=audit['batches'][bid];source=job['input'];counts=job['counts']
        _need(job['status']=='committed' and job['error'] is None and job['binding_sha256']==digest(source),'Audit job chưa committed hoặc sai binding')
        exact_shape(counts,COUNT_FIELDS,'batch counts')
        for count in counts.values():integer(count,'committed count')
        _need(counts['ai_unprocessed']==0 and counts['generated']==sum(v for k,v in counts.items() if k!='generated') and
              counts['accepted']==len(by_batch[bid]) and counts['accepted']>0,'Audit counts không cân bằng')
        ev=train['evidence']['manual:'+bid]
        _need(all(ev.get(k)==v for k,v in source.items()),'Train evidence khác audit input')
        _need(all(p['source']['ordinal']<counts['generated'] for p in by_batch[bid]),'Ordinal ngoài raw count đã audit')
        group=source['target']['group'];cumulative[group]+=counts['accepted']
        validate_audit(job['audit'],counts,job['status'],group,cumulative,audit['scope']['targets'])
    return {'schema_version':1,'kind':'phase02-dataset-handoff','scope':'all-split-integrity-only',
        'manifest_ref':config['dataset']['manifest_ref'],'manifest_sha256':digest(m),
        'manifest_file_sha256':config['dataset']['manifest_file_sha256'],
        'artifacts':deepcopy(m['artifacts']),'binding':deepcopy(m['binding']),'counts':deepcopy(m['counts']),
        'purpose':held['purpose'],'normalization_version':NORMALIZATION_VERSION,
        'unique_pair_ids':len(ids),'unique_normalized_pairs':len(keys),'cross_split_overlap':0,
        'test_development':0,'model_loaded':False,'test_evaluated':False,
        'total_pairs':summary['total_pairs']}


def read_handoff_metadata(project_root, config):
    """Đọc manifest và báo cáo đã pin, không mở train/validation/test."""
    root=Path(project_root).absolute();m=read_dataset_manifest(root,config);d=config['dataset']
    _need(d['verification_ref'] is not None,'Chưa có báo cáo bàn giao đã pin')
    report=_doc(root,d['verification_ref'],'artifacts/phase02')
    _need(digest(report)==d['verification_sha256'],'Báo cáo bàn giao hash khác pin')
    exact_shape(report, ('schema_version','kind','scope','manifest_ref','manifest_sha256','manifest_file_sha256',
                        'artifacts','binding','counts','purpose','normalization_version','unique_pair_ids',
                        'unique_normalized_pairs','cross_split_overlap','test_development','model_loaded',
                        'test_evaluated','total_pairs'), 'handoff report')
    _need(type(report['schema_version']) is int and report['schema_version']==1 and report.get('kind')=='phase02-dataset-handoff' and
          report.get('scope')=='all-split-integrity-only','Sai loại báo cáo bàn giao')
    for key in ('unique_pair_ids','unique_normalized_pairs','cross_split_overlap','test_development','total_pairs'):
        integer(report[key],key)
    _need(report['model_loaded'] is False and report['test_evaluated'] is False,'Handoff không phải kết quả model/test')
    for key,expected in [('manifest_ref',d['manifest_ref']),('manifest_sha256',d['manifest_sha256']),
        ('manifest_file_sha256',d['manifest_file_sha256']),('artifacts',m['artifacts']),('binding',m['binding']),
        ('counts',m['counts']),('normalization_version',NORMALIZATION_VERSION)]:
        _need(report.get(key)==expected,'Báo cáo không bind đúng dataset: '+key)
    total=sum(sum(c.values()) for c in m['counts'].values())
    _need(report.get('unique_pair_ids')==report.get('unique_normalized_pairs')==report.get('total_pairs')==total and
          report.get('cross_split_overlap')==0 and report.get('test_development')==0,'Báo cáo unique/disjoint không khớp')
    text(report.get('purpose'),'handoff purpose')
    return m,report


def load_split(project_root, config, *, split, usage, freeze_metadata=None):
    """Reader chọn split; test evaluator chưa có nên metadata freeze không mở được test."""
    allowed={'train':{'train','token_audit','preflight'},
             'validation':{'validation','baseline_validation','checkpoint_validation','selection'}}
    if split=='test':
        if freeze_metadata is not None:validate_test_gate(freeze_metadata)
        raise PipelineError('NOT_IMPLEMENTED: cần verifier freeze/evidence thực thi trước đọc test để evaluate')
    _need(split in allowed and usage in allowed[split],'Split không được phép cho thao tác này; chưa I/O dataset')
    root=Path(project_root).absolute();m,report=read_handoff_metadata(root,config)
    value=_records(root,m,split,report['purpose'])
    if split=='train':
        final=m['binding']['finalized_train']
        records=read_finalized_train(_safe_path(root,final['train_ref'],prefix='data/train/finalized'),
                                    final['train_sha256'],m['counts']['train'])['accepted']
        _need(records==value['records'],'Train khác finalized đã pin')
    return {**value,'manifest_sha256':config['dataset']['manifest_sha256'],
            'counts':deepcopy(m['counts'][split]),'usage':usage,
            'global_integrity_source':'pinned Phase2 handoff report; không mở split khác',
            'verification_sha256':config['dataset']['verification_sha256']}


def load_frozen_test(project_root, config, *, run_id, release_variant='original', test_protocol=None):
    """Đường duy nhất mở test cho evaluator: kiểm freeze + artifact/evidence thật trước I/O test."""
    from .backend import execution_guard
    from .completion import verify_freeze
    from .workspace import TeacherWorkspace
    execution_guard(config, True)
    root=Path(project_root).absolute()
    ws=TeacherWorkspace(root,run_id,execution_enabled=True,release_variant=release_variant)
    verify_freeze(ws,root,config)
    frozen = None
    if test_protocol is not None:
        from .contracts import TEST_SOURCE_PROTOCOL
        from .test_policy import verify_test_freeze
        if test_protocol != TEST_SOURCE_PROTOCOL: raise PipelineError('Sai test protocol')
        frozen = verify_test_freeze(ws,config)  # Trước I/O corpus test.
    manifest,report=read_handoff_metadata(root,config)
    value=_records(root,manifest,'test',report['purpose'])
    extra = {}
    if frozen is not None:
        from .test_policy import input_binding
        from .tokenization import translation_examples
        examples = translation_examples(value['records'])
        if digest(examples) != frozen['examples_sha256'] or len(examples) != frozen['directed_examples']:
            raise PipelineError('Test sources khác membership/hash đã audit')
        extra['test_input_policy'] = input_binding(ws,frozen)
    return {**value,**extra,'counts':deepcopy(manifest['counts']['test']), 'usage':'frozen_test',
            'manifest_sha256':config['dataset']['manifest_sha256'],
            'verification_sha256':config['dataset']['verification_sha256']}
