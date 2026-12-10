"""Phase3 evaluation primitives: exact input protocol, no exact output gate."""
import json
from pathlib import Path

from core9.phase01.storage import canonical, digest, unique_object
from core9.phase02.tokenization import ENCODING_POLICY, Seq2SeqCollator, translation_examples
from core9.phase02.validation import generate_details, generation_statistics, corpus_metrics, remove_prefix
from .workspace import file_hash, json_file, need, publish


def read_examples(root, handoff, split):
    from core9.phase02.dataset import read_handoff_metadata, _records
    need(split in ('validation','test'), 'Chỉ đọc validation/test theo stage')
    cfg = handoff['handoff']['teacher_config']
    manifest, metadata = read_handoff_metadata(root, cfg)
    records = _records(Path(root), manifest, split, metadata['purpose'])
    examples = translation_examples(records['records'])
    expected = handoff['validation_report']['identity']['examples_sha256'] if split == 'validation' else handoff['test_freeze']['examples_sha256']
    count = handoff['validation_report']['count'] if split == 'validation' else handoff['test_freeze']['directed_examples']
    need(digest(examples) == expected and len(examples) == count, 'Membership/order/input/reference khác Phase2')
    return examples


def protocol(handoff, split):
    cfg = handoff['handoff']['teacher_config']
    return {'source_max_tokens':cfg['training']['source_max_tokens'] if split == 'validation'
            else handoff['test_freeze']['source_max_tokens'], 'encoding_policy':ENCODING_POLICY,
            'decoding':cfg['evaluation']['decoding'], 'metric_config':cfg['evaluation'],
            'truncation':False, 'skip':False, 'batch_size':1}


def evaluate(model, tokenizer, examples, *, folder, binding, split, evaluation_protocol,
             generate=generate_details, progress=None, freeze=None,checkpoint=None,on_report=None):
    """Dependency injection is for scripted CPU tests; production calls generate_details."""
    p = evaluation_protocol
    tokenizer.padding_side = 'right'
    collator = Seq2SeqCollator(tokenizer, source_limit=p['source_max_tokens'])
    need(examples and len({s['sample_id'] for s in examples}) == len(examples), 'Samples rỗng/trùng')
    def validate(index,row,unused_folder):
        validate_prediction(row, examples[index], p)
    if checkpoint is not None:
        checkpoint.bind_units([s['sample_id'] for s in examples],validate);checkpoint.boundary()
    predictions = [r['payload'] for r in checkpoint.records] if checkpoint else []
    for index, sample in enumerate(examples[len(predictions):],len(predictions)+1):
        if checkpoint:checkpoint.boundary()
        details = generate(model, tokenizer, collator, sample, p['decoding'])
        language = 'vi' if sample['direction'] == 'en_to_vi' else 'en'
        prediction = remove_prefix(details['raw_prediction'], language)
        reference = remove_prefix(sample['target'], language)
        row={**sample, **details, 'prediction':prediction, 'reference':reference}
        validate(index-1,row,None)
        if checkpoint:checkpoint.commit(row)
        predictions.append(row)
        if progress: progress(index, len(examples), sample['sample_id'])
        if checkpoint:checkpoint.boundary()
    def write(destination):
        raw = b''.join(canonical(row) + b'\n' for row in predictions)
        (destination / 'predictions.jsonl').write_bytes(raw)
        report = {'schema_version':1,'kind':'phase03-' + split, 'binding':binding, 'split':split,
              'protocol':p,'examples_sha256':digest(examples),'count':len(examples),
              'prediction_sha256':file_hash(destination / 'predictions.jsonl'),
              'metrics':corpus_metrics(predictions,p['metric_config']),
              'generation_statistics':generation_statistics(predictions,p['metric_config']['cap_hit_policy']),
              'exact_teacher_output_required':False}
        if freeze is not None: report['freeze'] = freeze
        publish(destination / 'report.json', report)
        if on_report:on_report(destination,report)
        return report
    if checkpoint:
        checkpoint.finish(split,write)
        return json_file(checkpoint.ws.path(split+'/report.json'))
    return write(Path(folder))


def validate_prediction(row, sample, p):
    language = 'vi' if sample['direction'] == 'en_to_vi' else 'en'
    need(set(row) == set(sample)|{'raw_prediction','generated_tokens','cap_hit','eos_found','prediction','reference'}
         and all(row[k] == value for k,value in sample.items())
         and isinstance(row['raw_prediction'],str)
         and row['prediction'] == remove_prefix(row['raw_prediction'],language)
         and row['reference'] == remove_prefix(sample['target'],language)
         and type(row['generated_tokens']) is int and 0 < row['generated_tokens'] <= p['decoding']['max_new_tokens']
         and type(row['cap_hit']) is bool and type(row['eos_found']) is bool
         and row['cap_hit'] is (row['generated_tokens'] == p['decoding']['max_new_tokens'])
         and (row['cap_hit'] or row['eos_found']), 'Prediction khác sample/protocol/flags')


def read_predictions(folder, report, *, examples=None):
    path = Path(folder) / 'predictions.jsonl'
    need(file_hash(path) == report['prediction_sha256'], 'Predictions đổi sau đánh giá')
    rows = [json.loads(line, object_pairs_hook=unique_object) for line in path.read_text(encoding='utf-8').splitlines()]
    need(type(report['count']) is int and report['count'] > 0 and len(rows) == report['count']
         and len({r['sample_id'] for r in rows}) == len(rows), 'Coverage predictions sai')
    if examples is not None:
        need(len(examples) == len(rows) and digest(examples) == report['examples_sha256'],
             'Membership predictions khác nguồn đã pin')
        for row,sample in zip(rows,examples):
            validate_prediction(row,sample,report['protocol'])
        need(report['metrics'] == corpus_metrics(rows,report['protocol']['metric_config']), 'Metric khác predictions/reference')
        need(report['generation_statistics'] == generation_statistics(rows,report['protocol']['metric_config']['cap_hit_policy']),
             'Thống kê cap/EOS khác predictions')
    return rows
