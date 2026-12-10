"""Entirely fabricated schema3 chain, tiny CPU weights and synthetic dataset only."""
from pathlib import Path
from copy import deepcopy

from core9.phase01.storage import atomic_document, canonical, digest
from core9.phase02.dataset import _records, read_handoff_metadata
from core9.phase02.tokenization import translation_examples, ENCODING_POLICY
from core9.phase02.validation import corpus_metrics, generation_statistics, remove_prefix
from core9.phase03.workspace import file_hash
from core9.phase03.model_io import file_inventory
from phase02.test_dataset import DatasetReaderTests
from phase03.test_transfer import TransferTests


def scripted_generate(model,tokenizer,collator,sample,decoding):
    return {'raw_prediction':sample['target'],'generated_tokens':3,'cap_hit':False,'eos_found':True}


class OfficialFixture:
    def __init__(self, case, mutate=None):
        self.mutate = mutate or {}
        self.dataset = DatasetReaderTests(); self.dataset.setUp()
        case.addCleanup(self.dataset.doCleanups)
        self.root = self.dataset.root; self.cfg = deepcopy(self.dataset.config)
        self.run_id = 'synthetic-teacher'; self.run = self.root / 'jobs/phase02' / self.run_id
        self.folder = self.run / 'release/teacher-merged'; self.folder.mkdir(parents=True)
        self.source = TransferTests.new_model(None)
        from safetensors.torch import save_file
        from core9.phase03.transfer import EMBEDDING_KEYS
        (self.folder/'config.json').write_bytes(canonical(self.source.config.to_dict()))
        save_file({k:t.contiguous().clone() for k,t in self.source.state_dict().items()
                   if k not in EMBEDDING_KEYS-{'shared.weight'}},str(self.folder/'model.safetensors'))
        from tokenizers import Tokenizer
        from tokenizers.models import WordLevel
        from tokenizers.pre_tokenizers import WhitespaceSplit
        from tokenizers.processors import TemplateProcessing
        from transformers import PreTrainedTokenizerFast
        tokenizer = Tokenizer(WordLevel({'[PAD]':0,'</s>':1,'[UNK]':2,'en:':3,'vi:':4},unk_token='[UNK]'))
        tokenizer.pre_tokenizer = WhitespaceSplit()
        tokenizer.post_processor = TemplateProcessing(single='$A </s>',special_tokens=[('</s>',1)])
        self.tokenizer = PreTrainedTokenizerFast(tokenizer_object=tokenizer,pad_token='[PAD]',eos_token='</s>',unk_token='[UNK]')
        self.tokenizer.save_pretrained(self.folder)
        (self.folder/'generation_config.json').write_bytes(canonical(self.source.generation_config.to_dict()))
        self.cfg['model'].update(revision='a'*40,tokenizer_revision='a'*40)
        self.cfg['training'].update(source_max_tokens=64,target_max_tokens=64)
        self.cfg['evaluation'].update(sacrebleu_version='2.6.0',cap_hit_policy='record_and_score',
            decoding={'num_beams':1,'do_sample':False,'max_new_tokens':10,'use_cache':False})
        manifest,metadata = read_handoff_metadata(self.root,self.cfg)
        self.examples = {s:translation_examples(_records(self.root,manifest,s,metadata['purpose'])['records']) for s in ('validation','test')}
        ids_ref = 'artifacts/phase02/synthetic-review.json'
        (self.root/ids_ref).parent.mkdir(parents=True,exist_ok=True)
        (self.root/ids_ref).write_bytes(canonical({'schema_version':1,'kind':'phase02-validation-review',
                                                'sample_ids':[s['sample_id'] for s in self.examples['validation']]}))
        self.cfg['evaluation'].update(review_ids_ref=ids_ref,review_ids_sha256=file_hash(self.root/ids_ref))
        cfg_sha = digest(self.cfg); policy_name = 'report-differences-no-exact-gate-v1'
        checkpoint_folder = self.run/'checkpoints/synthetic-step'; checkpoint_folder.mkdir(parents=True)
        for name in ('adapter_weights','adapter_config'): (checkpoint_folder/(name+'.state')).write_bytes(b'SYNTHETIC '+name.encode())
        files = {n:{'ref':n+'.state','sha256':file_hash(checkpoint_folder/(n+'.state'))} for n in ('adapter_weights','adapter_config')}
        adapter_sha = files['adapter_weights']['sha256']
        (checkpoint_folder/'manifest.json').write_bytes(canonical({'schema_version':1,'kind':'training_resume','completed':True,
              'binding':{'run_id':self.run_id,'base_revision':'a'*40,'dataset_manifest_sha256':self.cfg['dataset']['manifest_sha256']},'files':files}))
        cp = {'ref':'checkpoints/synthetic-step','sha256':file_hash(checkpoint_folder/'manifest.json')}
        reference = self.report('evaluation/validation/reference/report.json','validation',cp)
        selection = self.put('release/selection.json',{'kind':'phase02-selection','run_id':self.run_id,
                  'evidence':{'config_sha256':cfg_sha,'checkpoint':cp,'adapter_sha256':adapter_sha,'validation':reference},
                  'review':{'decision':'accept','evidence':{'config_sha256':cfg_sha,'checkpoint':cp,'adapter_sha256':adapter_sha,'validation':reference}}})
        artifact = self.put('release/teacher-merged/artifact.json',{'schema_version':1,'kind':'phase02-merged-model',
                    'selection':selection,'config_sha256':cfg_sha,'files':file_inventory(self.folder)})
        val = self.report('evaluation/validation/merged/report.json','validation',artifact)
        legacy = self.put('release/merge-verification.json',{'kind':'phase02-merge-verification','accepted':False})
        decision = self.put('configs/phase02/merged-release.json',{'kind':'phase02-merged-release-decision','decision':'use-selected-merged',
                 'policy':policy_name,'release_variant':'original','run_id':self.run_id,'artifact':artifact,'selection':selection,'config_sha256':cfg_sha})
        comparison = self.put('release/merge-comparison.json',{'schema_version':1,'kind':'phase02-merge-comparison',
                 'run_id':self.run_id,'release_variant':'original','release_decision':decision,'artifact':artifact,
                 'selection':selection,'legacy_verification':legacy,'config_sha256':cfg_sha,'merged_validation':val,'reference_validation':reference})
        import core9.phase03.workspace as w
        af = w.json_file(self.folder/'artifact.json')['files']
        token_sha = digest({k:v for k,v in af.items() if k.startswith(('tokenizer','special_tokens','added_tokens','spiece'))})
        frozen_payload = {'schema_version':2,'kind':'teacher_merged_freeze','policy':policy_name,'run_id':self.run_id,'release_variant':'original',
              'base_revision':self.cfg['model']['revision'],'directions':self.cfg['evaluation']['directions'],
              'merged_artifact_sha256':artifact['sha256'],'release_decision':decision,'merge_comparison':comparison,'selected_adapter_sha256':adapter_sha,
              'inference_config_sha256':digest(self.cfg['evaluation']['decoding']),'metric_config_sha256':digest(self.cfg['evaluation']),
              'tokenizer_artifact_sha256':token_sha}
        frozen_payload['validation_verification'] = {'status':'compared','split':'validation','run_id':self.run_id,'report_sha256':val['sha256'],
              **{k:frozen_payload[k] for k in ('merged_artifact_sha256','selected_adapter_sha256','tokenizer_artifact_sha256','inference_config_sha256','metric_config_sha256')}}
        freeze = self.put('release/freeze.json',frozen_payload)
        binding = {'run_id':self.run_id,'artifact':artifact,'teacher_freeze':freeze,'teacher_config_sha256':cfg_sha,
                   'release_variant':'original','encoding_policy':ENCODING_POLICY,
                   'verification_sha256':self.cfg['dataset']['verification_sha256'],
                   'tokenizer_revision':self.cfg['model']['tokenizer_revision'],
                   'model_manifest_sha256':self.cfg['model']['artifact_manifest_sha256'],
                   'manifest_sha256':self.cfg['dataset']['manifest_sha256'],
                   'decoding_sha256':digest(self.cfg['evaluation']['decoding']),'metric_config_sha256':digest(self.cfg['evaluation'])}
        test_examples = self.examples['test']; count = len(test_examples)
        audit = self.put('artifacts/phase02/synthetic-source-audit.json',{'kind':'phase02-test-source-audit','binding':binding,
                    'count':count,'examples_sha256':digest(test_examples),'source_max_tokens':64,'truncated_examples':0,
                    'samples':[{'sample_id':s['sample_id'],'source_tokens':4,'eos_last':True} for s in test_examples]})
        policy = self.put('configs/phase02/test-source-v2.json',{'kind':'phase02-test-source-policy','protocol':'source-v2',
                    'truncation':False,'add_special_tokens':True,'models':['baseline','merged'],'audit':audit,'source_max_tokens':64,'binding':binding})
        tf = self.put('release/test-source-v2/freeze.json',{'schema_version':3,'kind':'teacher_test_freeze','protocol':'source-v2',
                    'run_id':self.run_id,'release_variant':'original','teacher_freeze':freeze,'source_policy':policy,'source_audit':audit,
                    'decoding_sha256':binding['decoding_sha256'],'metric_config_sha256':binding['metric_config_sha256'],
                    'source_max_tokens':64,'directed_examples':count,'examples_sha256':digest(test_examples)})
        test_binding = {'freeze':tf,'source_policy':policy,'source_audit':audit,'protocol':'source-v2','source_max_tokens':64}
        reports = {name:self.report('evaluation/test/source-v2/'+name+'/report.json','test',tf if name=='merged' else 'pretrained',test_binding)
                   for name in ('baseline','merged')}
        summary = self.put('release/test-source-v2/test-summary.json',{'schema_version':2,'kind':'phase02-final-test','run_id':self.run_id,
                         'freeze':tf,'selection_after_test':False,'test_protocol':'source-v2','count_per_model':count,'reports':reports})
        self.pin = self.put('release/test-source-v2/phase03-handoff.json',{'schema_version':3,'kind':'phase03-teacher-handoff',
                    'run_id':self.run_id,'release_variant':'original','test_protocol':'source-v2','policy':policy_name,
                    'model_ref':'release/teacher-merged','phase03_method':'shrink-t5-and-copy-compatible-weights',
                    'teacher_generated_training_labels':False,'glossary_role':'independent-lookup-on-output-B','student_quality_verified':False,
                    'model_manifest':artifact,'freeze':freeze,'test_freeze':tf,'selection':selection,'release_decision':decision,
                    'merge_comparison':comparison,'merge_verification':legacy,'test_input_policy':policy,'test_source_audit':audit,
                    'test_summary':summary,'teacher_config':self.cfg})
        self.pin['ref'] = 'jobs/phase02/'+self.run_id+'/'+self.pin['ref']
        gref = 'configs/phase01/synthetic-glossary.json'; (self.root/gref).write_bytes(b'{}')
        from core9.phase03.transfer import A_LAYERS
        self.config = {'schema_version':1,'run_id':'synthetic-A','teacher_handoff':self.pin,'candidate':'A-10-10',
                       'mapping':{'encoder':list(A_LAYERS),'decoder':list(A_LAYERS)},'device':'cuda:0',
                       'benchmark':{'warmup':1,'repeats':2},'glossary':{'session_ref':'data/glossary/synthetic',
                       'binding_ref':gref,'binding_sha256':file_hash(self.root/gref)}}

    def put(self, ref, value):
        value = deepcopy(value)
        if ref in self.mutate: self.mutate[ref](value)
        path = self.root/ref if ref.startswith(('configs/','artifacts/')) else self.run/ref
        atomic_document(path,value)
        return {'ref':ref,'sha256':file_hash(path)}

    def report(self,ref,split,checkpoint,test_binding=None):
        rows = []
        for s in self.examples[split]:
            language = 'vi' if s['direction']=='en_to_vi' else 'en'
            rows.append({**s,**scripted_generate(None,None,None,s,None),
                         'prediction':remove_prefix(s['target'],language),'reference':remove_prefix(s['target'],language)})
        path = self.run/Path(ref).parent/'predictions.jsonl';path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b''.join(canonical(row)+b'\n' for row in rows))
        binding = {'split':split,'checkpoint':checkpoint,'teacher_config_sha256':digest(self.cfg),
                   'verification_sha256':self.cfg['dataset']['verification_sha256'],
                   'model_manifest_sha256':self.cfg['model']['artifact_manifest_sha256'],'encoding_policy':ENCODING_POLICY,
                   'manifest_sha256':self.cfg['dataset']['manifest_sha256']}
        if test_binding: binding['test_input_policy'] = test_binding
        return self.put(ref,{'kind':'phase02-'+split,'count':len(rows),'prediction_sha256':file_hash(path),
                            'identity':{'binding':binding,'examples_sha256':digest(self.examples[split]),
                            'decoding':self.cfg['evaluation']['decoding'],'metric_config':self.cfg['evaluation']},
                            'metrics':corpus_metrics(rows,self.cfg['evaluation']),
                            'generation_statistics':generation_statistics(rows,'record_and_score')})
