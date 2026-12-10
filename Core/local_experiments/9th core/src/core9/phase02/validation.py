"""Giữ predictions/flags/metric theo split; reader test có gate freeze riêng."""

from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
import uuid

from core9.phase01.storage import PipelineError, canonical, digest, checked_document
from .checkpoint import decode, write_checked, byte_hash
from .configuration import GROUPS, DIRECTIONS
from .runner import ValidationPaused


def remove_prefix(text, language):
    prefix=language+':'
    if text.startswith(prefix):
        text=text[len(prefix):]
        if text.startswith(' '):text=text[1:]
    return text


def generate_details(model,tokenizer,collator,sample,decoding):
    """Giữ output thực và trạng thái dừng; không thêm EOS hoặc sửa bản dịch."""
    import torch
    device=next(model.parameters()).device
    inputs={k:v.to(device) for k,v in collator.inputs([sample]).items()}
    with torch.inference_mode():generated=model.generate(**inputs,**decoding)
    ids=generated[0].tolist()
    cap_hit=len(ids)>=decoding['max_new_tokens']+1
    if tokenizer.eos_token_id is None:
        raise PipelineError('Tokenizer thiếu EOS')
    eos_found=tokenizer.eos_token_id in ids[1:]
    if not cap_hit and not eos_found:
        raise PipelineError('Sinh chưa EOS, cần kiểm lại điều kiện dừng')
    if len(ids)-1>decoding['max_new_tokens']:
        raise PipelineError('Generator vượt giới hạn token đã khai báo')
    return {'raw_prediction':tokenizer.decode(ids,skip_special_tokens=True),
            'cap_hit':cap_hit,'eos_found':eos_found,'generated_tokens':len(ids)-1}


def generate_sample(model,tokenizer,collator,sample,decoding):
    """Probe khả thi vẫn yêu cầu hoàn tất trước cap; không đổi contract cũ."""
    result=generate_details(model,tokenizer,collator,sample,decoding)
    if result['cap_hit']:
        raise PipelineError('Sinh chạm trần max_new_tokens, kể cả forced EOS')
    return result['raw_prediction']


def generation_statistics(predictions, policy):
    def counts(rows):
        return {'count':len(rows),'cap_hits':sum(row['cap_hit'] for row in rows),
                'without_eos':sum(not row['eos_found'] for row in rows)}
    return {'cap_hit_policy':policy,**counts(predictions),
            'cap_hit_ids':[row['sample_id'] for row in predictions if row['cap_hit']],
            'by_direction':{direction:{group:counts([row for row in predictions
                if row['direction']==direction and (group=='all' or row['group']==group)])
                for group in ('all',*GROUPS)} for direction in DIRECTIONS}}


def corpus_metrics(predictions, metric_config):
    from sacrebleu.metrics import BLEU, CHRF
    import sacrebleu
    if sacrebleu.__version__!=metric_config['sacrebleu_version']:
        raise PipelineError('SacreBLEU khác pin')
    scores={}
    for direction in DIRECTIONS:
        scores[direction]={}
        for group in ('all',*GROUPS):
            rows=[p for p in predictions if p['direction']==direction and (group=='all' or p['group']==group)]
            if not rows:
                scores[direction][group]={'count':0,'chrf++':None,'bleu':None,'signatures':None}
                continue
            hyp=[p['prediction'] for p in rows];ref=[[p['reference'] for p in rows]]
            chrf=CHRF(beta=metric_config['chrf']['beta'],word_order=metric_config['chrf']['word_order'])
            bleu=BLEU(**metric_config['bleu'])
            scores[direction][group]={'count':len(rows),'chrf++':chrf.corpus_score(hyp,ref).score,
                'bleu':bleu.corpus_score(hyp,ref).score,
                'signatures':{'chrf++':str(chrf.get_signature()),'bleu':str(bleu.get_signature())}}
    return scores


def read_validation_artifact(folder, *, expected_identity=None, expected_report_sha256=None,
                             expected_kind='phase02-validation'):
    folder=Path(folder);raw=(folder/'report.json').read_bytes();report=checked_document(decode(raw))
    predictions=(folder/'predictions.jsonl').read_bytes()
    if (expected_kind not in ('phase02-validation','phase02-test') or report.get('kind')!=expected_kind or type(report.get('schema_version')) is not int
            or report['schema_version']!=1 or type(report.get('count')) is not int or report['count']<1
            or report.get('prediction_sha256')!=byte_hash(predictions)
            or len(predictions.splitlines())!=report['count']):
        raise PipelineError('Validation artifact khác schema/hash/count')
    if expected_identity is not None and report.get('identity')!=expected_identity:
        raise PipelineError('Validation artifact tồn tại khác identity; không ghi đè')
    if expected_report_sha256 is not None and byte_hash(raw)!=expected_report_sha256:
        raise PipelineError('Validation report khác hash đã checkpoint')
    metric_config=report.get('identity',{}).get('metric_config',{})
    if 'cap_hit_policy' in metric_config or 'generation_statistics' in report:
        policy=metric_config.get('cap_hit_policy','stop')
        if policy not in ('stop','record_and_score'):
            raise PipelineError('Validation cap_hit_policy không hợp lệ')
        rows=[decode(line) for line in predictions.splitlines()]
        limit=report['identity']['decoding']['max_new_tokens']
        for row in rows:
            if (type(row.get('cap_hit')) is not bool or type(row.get('eos_found')) is not bool
                    or type(row.get('generated_tokens')) is not int or not 1<=row['generated_tokens']<=limit
                    or row['cap_hit']!=(row['generated_tokens']>=limit)
                    or (not row['cap_hit'] and not row['eos_found'])
                    or (policy=='stop' and row['cap_hit'])):
                raise PipelineError('Validation generation flags không hợp lệ')
        if report.get('generation_statistics')!=generation_statistics(rows,policy):
            raise PipelineError('Validation generation statistics khác predictions')
        for direction,groups in report['generation_statistics']['by_direction'].items():
            for group,statistics in groups.items():
                if report['metrics'][direction][group]['count']!=statistics['count']:
                    raise PipelineError('Validation metric counts không phủ đủ predictions')
    return report,byte_hash(raw)


def evaluate_validation(model, tokenizer, collator, examples, *, output_dir, binding, decoding,
                        metric_config, should_pause=None, on_progress=None):
    """Caller giữ writer/scope output và cấp examples từ reader validation; không reader test."""
    if binding.get('split')!='validation':raise PipelineError('Evaluator này chỉ nhận validation, test đóng')
    return _evaluate(model,tokenizer,collator,examples,output_dir=output_dir,binding=binding,decoding=decoding,
                     metric_config=metric_config,should_pause=should_pause,on_progress=on_progress)


def evaluate_test(model, tokenizer, collator, examples, **kwargs):
    """Chỉ gọi sau reader load_frozen_test; không dùng cho lựa chọn teacher."""
    if kwargs['binding'].get('split')!='test':raise PipelineError('Sai split test')
    return _evaluate(model,tokenizer,collator,examples,**kwargs)


def _evaluate(model, tokenizer, collator, examples, *, output_dir, binding, decoding,
              metric_config, should_pause=None, on_progress=None):
    artifact_kind='phase02-'+binding['split']
    cap_policy=metric_config.get('cap_hit_policy','stop')
    if cap_policy not in ('stop','record_and_score'):
        raise PipelineError('cap_hit_policy chưa hợp lệ')
    if not examples or len({p['sample_id'] for p in examples})!=len(examples):
        raise PipelineError('Validation rỗng/trùng mẫu')
    pairs={}
    for sample in examples:
        if sample['direction'] not in DIRECTIONS or sample['group'] not in GROUPS:raise PipelineError('Sai group/hướng validation')
        key=(sample['pair_id'],sample['group']);pairs.setdefault(key,set()).add(sample['direction'])
    if any(v!=set(DIRECTIONS) for v in pairs.values()):raise PipelineError('Validation thiếu một hướng của cặp')
    identity={'binding':binding,'examples_sha256':digest(examples),'decoding':decoding,
              'metric_config':metric_config,'prefix_policy':'remove-leading-language-colon-one-space-only'}
    output_dir=Path(output_dir)
    if output_dir.exists():
        report,report_sha=read_validation_artifact(output_dir,expected_identity=identity,expected_kind=artifact_kind)
        if report['count']!=len(examples):raise PipelineError('Validation count không phủ view')
        return {'report_sha256':report_sha,'count':len(examples),
                'cap_hits':report.get('generation_statistics',{}).get('cap_hits',0)}
    import torch
    output_dir.parent.mkdir(parents=True,exist_ok=True)
    temporary=output_dir.with_name('.pending-'+output_dir.name+'-'+uuid.uuid4().hex)
    temporary.mkdir()
    predictions=[];mode=model.training;device=next(model.parameters()).device
    try:
        model.eval()
        for i,sample in enumerate(examples):
            if should_pause is not None and should_pause():raise ValidationPaused('Pause trong validation')
            generated=generate_details(model,tokenizer,collator,sample,decoding)
            if generated['cap_hit']:
                if cap_policy=='stop':
                    raise PipelineError('Sinh chạm trần max_new_tokens: '+sample['sample_id'])
                print(f"[validation-cap-hit] sample_id={sample['sample_id']!a} tokens={generated['generated_tokens']} "
                      f"eos={generated['eos_found']} policy=record_and_score",flush=True)
            text=generated['raw_prediction']
            language='vi' if sample['direction']=='en_to_vi' else 'en'
            predictions.append({k:sample[k] for k in ('sample_id','pair_id','group','direction')})
            predictions[-1].update(raw_prediction=text,prediction=remove_prefix(text,language),
                                   reference=remove_prefix(sample['target'],language),
                                   cap_hit=generated['cap_hit'],eos_found=generated['eos_found'],
                                   generated_tokens=generated['generated_tokens'])
            if on_progress is not None:on_progress(i+1,len(examples))
        raw=b''.join(canonical(p)+b'\n' for p in predictions)
        write_checked(temporary/'predictions.jsonl',raw)
        report={'schema_version':1,'kind':artifact_kind,'identity':identity,'count':len(predictions),
                'prediction_sha256':byte_hash(raw),'metrics':corpus_metrics(predictions,metric_config),
                'generation_statistics':generation_statistics(predictions,cap_policy)}
        report['content_sha256']=digest(report)
        report_raw=canonical(report);write_checked(temporary/'report.json',report_raw)
        os.rename(temporary,output_dir)
        return {'report_sha256':byte_hash(report_raw),'count':len(predictions),
                'cap_hits':report['generation_statistics']['cap_hits']}
    finally:model.train(mode)
