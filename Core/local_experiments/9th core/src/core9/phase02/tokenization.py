"""View hai hướng, audit token và padding; không cắt, loại hoặc sửa câu."""

from collections import Counter
import math

from core9.phase01.storage import PipelineError, digest
from .configuration import GROUPS, DIRECTIONS
from .data import directed_examples


ENCODING_POLICY = 'prefix-language-v1/add_special_tokens/no-truncation/right-label-pad-minus100'


def translation_examples(records):
    return [{'sample_id': f'{p.pair_id}/{p.direction}', **vars(p)} for p in directed_examples(records)]


class Seq2SeqCollator:
    def __init__(self, tokenizer, *, source_limit=None, target_limit=None):
        if tokenizer.pad_token_id is None:
            raise PipelineError('Tokenizer thiếu pad_token_id')
        self.tokenizer, self.source_limit, self.target_limit = tokenizer, source_limit, target_limit

    def _source(self, sample):
        if sample['direction'] not in DIRECTIONS or sample['group'] not in GROUPS:
            raise PipelineError('Mẫu thiếu direction/group hợp lệ')
        source = sample.get('source')
        if not isinstance(source, str):
            raise PipelineError(f"Input nguồn không phải chuỗi: {sample['sample_id']}")
        src = self.tokenizer(source, add_special_tokens=True, truncation=False, padding=False)
        count = len(src['input_ids'])
        language = 'en:' if sample['direction'] == 'en_to_vi' else 'vi:'
        content = source[len(language):] if source.startswith(language) else source
        if not content.strip() or not count:
            raise PipelineError(f"Input nguồn rỗng: {sample['sample_id']}; source_tokens={count}; source_limit={self.source_limit}")
        if self.source_limit is not None and count > self.source_limit:
            raise PipelineError(f"Vượt length policy, không truncate: {sample['sample_id']}; source_tokens={count}; source_limit={self.source_limit}")
        return src

    def inputs(self, samples):
        if not samples:raise PipelineError('Batch rỗng')
        batch=self.tokenizer.pad([self._source(s) for s in samples],padding=True,return_tensors='pt')
        return {key:batch[key] for key in ('input_ids','attention_mask')}

    def encode(self, sample):
        src=self._source(sample)
        tgt = self.tokenizer(text_target=sample['target'], add_special_tokens=True, truncation=False, padding=False)
        if not src['input_ids'] or not tgt['input_ids']:
            raise PipelineError('Tokenizer trả chuỗi token rỗng')
        return src, tgt['input_ids']

    def __call__(self, samples):
        import torch
        sources, labels = [], []
        for sample in samples:
            source, target = self.encode(sample)
            if ((self.source_limit is not None and len(source['input_ids']) > self.source_limit)
                    or (self.target_limit is not None and len(target) > self.target_limit)):
                raise PipelineError(f"Vượt length policy, không truncate: {sample['sample_id']}; source_tokens={len(source['input_ids'])}; source_limit={self.source_limit}; target_tokens={len(target)}; target_limit={self.target_limit}")
            sources.append(source); labels.append(target)
        if not sources:
            raise PipelineError('Batch rỗng')
        batch = self.tokenizer.pad(sources, padding=True, return_tensors='pt')
        width = max(map(len, labels))
        batch['labels'] = torch.tensor([row + [-100] * (width-len(row)) for row in labels], dtype=torch.long)
        return {key: batch[key] for key in ('input_ids','attention_mask','labels')}


def audit_tokens(examples, tokenizer, *, binding):
    """Chỉ gọi với view train đã được reader cấp; report không chứa câu nguồn."""
    if binding.get('split') != 'train':
        raise PipelineError('Audit token chỉ dùng train')
    collator = Seq2SeqCollator(tokenizer)
    strata, longest, stratum_longest = {}, [], {}
    ids = set()
    for sample in examples:
        if sample['sample_id'] in ids:
            raise PipelineError('Trùng sample_id khi audit')
        ids.add(sample['sample_id'])
        source, target = collator.encode(sample)
        a, b = len(source['input_ids']), len(target)
        for key in ('all', sample['direction']+'/'+sample['group']):
            bucket = strata.setdefault(key, {'source': [], 'target': []})
            bucket['source'].append(a); bucket['target'].append(b)
        row={'sample_id':sample['sample_id'],'source_tokens':a,'target_tokens':b}
        longest.append(row)
        key=sample['direction']+'/'+sample['group']
        if key not in stratum_longest or max(a,b)>max(stratum_longest[key]['source_tokens'],stratum_longest[key]['target_tokens']):
            stratum_longest[key]=row
    if not ids:
        raise PipelineError('Train rỗng')
    def stats(values):
        ordered=sorted(values);n=len(values)
        return {'count':n,'min':ordered[0],'max':ordered[-1],'mean':sum(ordered)/n,
                **{f'p{p}':ordered[max(0,math.ceil(p*n/100)-1)] for p in (50,90,95,99)}}
    return {'schema_version':1,'kind':'phase02-token-audit','binding':binding,
            'encoding_policy':ENCODING_POLICY,'examples_sha256':digest(examples),
            'directed_examples':len(examples), 'coverage':dict(Counter(s['direction']+'/'+s['group'] for s in examples)),
            'statistics':{key:{side:stats(v) for side,v in bucket.items()} for key,bucket in strata.items()},
            'longest_by_stratum':stratum_longest,
            'longest':sorted(longest,key=lambda r:max(r['source_tokens'],r['target_tokens']),reverse=True)[:16],
            'truncated_examples':0}


def require_audit(report, examples, binding, source_limit, target_limit):
    if (report.get('kind') != 'phase02-token-audit' or report.get('schema_version') != 1
            or report.get('binding') != binding or report.get('examples_sha256') != digest(examples)
            or report.get('encoding_policy') != ENCODING_POLICY or report.get('truncated_examples') != 0
            or report.get('directed_examples') != len(examples)):
        raise PipelineError('Audit không bind đúng train/tokenizer/encoding')
    if type(source_limit) is not int or type(target_limit) is not int or min(source_limit,target_limit)<1:
        raise PipelineError('Chưa chốt giới hạn token từ audit')
    if (report['statistics']['all']['source']['max'] > source_limit
            or report['statistics']['all']['target']['max'] > target_limit):
        raise PipelineError('Length policy không phủ toàn train; không truncate hoặc bỏ mẫu')
