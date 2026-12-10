"""T5/tokenizer rất nhỏ tạo local, fixture độc lập; không EnViT5/PEFT/FP16/CUDA."""

from copy import deepcopy
import io
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

import torch
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import WhitespaceSplit
from tokenizers.processors import TemplateProcessing
from transformers import PreTrainedTokenizerFast, T5Config, T5ForConditionalGeneration

from phase02 import test_dataset as dataset_fixtures
from core9.phase01.storage import PipelineError, canonical, digest
from core9.phase02.backend import execution_guard
from core9.phase02.checkpoint import byte_hash
from core9.phase02.cli import main
from core9.phase02.dataset import load_split
from core9.phase02.local_model import environment_inventory, require_environment, verify_local_snapshot, load_tokenizer, file_sha256
from core9.phase02.runner import TrainingRunner, ValidationPaused
from core9.phase02.tokenization import Seq2SeqCollator, translation_examples, audit_tokens, require_audit
from core9.phase02.torch_engine import TorchEngine, load_tensors
from core9.phase02.validation import evaluate_validation, corpus_metrics, remove_prefix


ROOT=Path(__file__).resolve().parents[2]


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads=torch.get_num_threads();torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f=dataset_fixtures.DatasetReaderTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.root=self.f.root;self.config=self.f.config
        self.folder=self.root/'artifacts/phase02/local-fixture'
        self.model_dir=self.folder/'model';self.token_dir=self.folder/'tokenizer'
        self.model_dir.mkdir(parents=True);self.token_dir.mkdir()
        vocab={'[PAD]':0,'</s>':1,'[UNK]':2,'en:':3,'vi:':4,'SYNTHETIC':5,'GIẢ':6,'LẬP':7}
        tokenizer=Tokenizer(WordLevel(vocab,unk_token='[UNK]'));tokenizer.pre_tokenizer=WhitespaceSplit()
        tokenizer.post_processor=TemplateProcessing(single='$A </s>',special_tokens=[('</s>',1)])
        self.tokenizer=PreTrainedTokenizerFast(tokenizer_object=tokenizer,pad_token='[PAD]',eos_token='</s>',unk_token='[UNK]')
        self.tokenizer.save_pretrained(self.token_dir)
        self.new_model().save_pretrained(self.model_dir)
        self.pin={'id':'synthetic-local-t5','revision':'1'*40,'tokenizer_revision':'2'*40,'adapter_count':1,
                  'artifact_manifest_ref':'artifacts/phase02/local-fixture/manifest.json','artifact_manifest_sha256':None}
        self.manifest={'schema_version':1,'kind':'phase02-local-model','model_id':self.pin['id'],
            'base_revision':self.pin['revision'],'tokenizer_revision':self.pin['tokenizer_revision'],
            'model_ref':self.model_dir.relative_to(self.root).as_posix(),
            'tokenizer_ref':self.token_dir.relative_to(self.root).as_posix(),
            'files':{p.relative_to(self.root).as_posix():{'sha256':file_sha256(p),'bytes':p.stat().st_size}
                for folder in (self.model_dir,self.token_dir) for p in folder.iterdir() if p.is_file()}}
        raw=canonical(self.manifest);(self.folder/'manifest.json').write_bytes(raw)
        self.pin['artifact_manifest_sha256']=byte_hash(raw)
        train=load_split(self.root,self.config,split='train',usage='train')
        validation=load_split(self.root,self.config,split='validation',usage='validation')
        self.train=translation_examples(train['records']);self.validation=translation_examples(validation['records'])
        for sample in self.train+self.validation:sample['sample_id']='synthetic-'+sample['sample_id']
        self.collator=Seq2SeqCollator(self.tokenizer,source_limit=64,target_limit=64)
        self.binding={'split':'train','fixture_manifest':self.config['dataset']['manifest_sha256'],
                      'tokenizer_fixture':self.pin['artifact_manifest_sha256']}
        self.metrics={**deepcopy(self.config['evaluation']),'sacrebleu_version':environment_inventory()['sacrebleu']}
        self.decoding={'num_beams':1,'do_sample':False,'max_new_tokens':6,'use_cache':False}

    def new_model(self):
        torch.random.default_generator.manual_seed(7)
        cfg=T5Config(vocab_size=8,d_model=8,d_kv=4,d_ff=16,num_layers=1,num_decoder_layers=1,
                     num_heads=2,pad_token_id=0,eos_token_id=1,decoder_start_token_id=0,dropout_rate=0.1,tie_word_embeddings=False)
        model=T5ForConditionalGeneration(cfg)
        # Fixture tự dự đoán EOS sớm bằng logits; không dùng forced EOS để giấu cap-hit.
        with torch.no_grad():
            for name,parameter in model.named_parameters():
                parameter.zero_()
                if name.endswith('layer_norm.weight'):parameter.fill_(1)
            model.shared.weight[:,0]=1
            model.lm_head.weight[1,0]=2
        model.config.use_cache=False;model.generation_config.forced_eos_token_id=None
        return model

    def runner(self,name,observer=None,callback=True):
        path=self.root/name;path.mkdir(exist_ok=True)
        model=self.new_model();optimizer=torch.optim.AdamW(model.parameters(),lr=0.01,foreach=False)
        steps=((len(self.train)+7)//8)*2
        scheduler=torch.optim.lr_scheduler.LambdaLR(optimizer,lambda step:max(0.,1-step/steps))
        engine=TorchEngine(model,optimizer,scheduler,lambda model,s:model(**self.collator([s])).loss,
                           loss_identity='synthetic-local-t5-seq2seq')
        settings={'schema_version':1,'mode':'synthetic_cpu','epochs':2,'accumulation':8,
                  'checkpoint_updates':1,'logging_updates':1,'seed':42,'data_seed':42}
        def evaluate(runner):
            def paused():
                runner._poll_pause();return runner.pause_requested
            output=runner.workspace.path('evaluation/epoch-'+str(runner.state['epoch_index']))
            report=evaluate_validation(model,self.tokenizer,self.collator,self.validation,output_dir=output,
                binding={'split':'validation','fixture':'local-T5','checkpoint':runner.state['last_checkpoint']},
                decoding=self.decoding,metric_config=self.metrics,should_pause=paused)
            # Deliberately consume RNG to prove validation cannot alter the training trajectory.
            random.random();torch.rand(1)
            return report
        return TrainingRunner(path,engine,self.train,settings,console=io.StringIO(),observer=observer,
                              epoch_callback=evaluate if callback else None)

    def test_local_snapshot_hash_revision_and_no_network_tokenizer_load(self):
        with patch('socket.socket',side_effect=AssertionError('Không network')):
            tokenizer,m=load_tokenizer(self.root,{'model':self.pin})
        self.assertEqual(m,self.manifest)
        self.assertEqual(tokenizer('en: SYNTHETIC')['input_ids'],[3,5,1])
        changed=deepcopy(self.pin);changed['revision']='3'*40
        with self.assertRaisesRegex(PipelineError,'revision'):verify_local_snapshot(self.root,changed)
        path=self.token_dir/'tokenizer.json';path.write_bytes(path.read_bytes()+b' ')
        with self.assertRaisesRegex(PipelineError,'bytes/hash'):verify_local_snapshot(self.root,self.pin)

    def test_unpinned_file_and_path_escape_are_rejected(self):
        (self.model_dir/'extra.json').write_bytes(b'{}')
        with self.assertRaisesRegex(PipelineError,'chưa pin'):verify_local_snapshot(self.root,self.pin)
        (self.model_dir/'extra.json').unlink()
        bad=deepcopy(self.pin);bad['artifact_manifest_ref']='../outside.json'
        with self.assertRaises(ValueError):verify_local_snapshot(self.root,bad)

    def test_actual_environment_is_reported_missing_peft_not_fake_success(self):
        inventory=environment_inventory();self.assertIsNotNone(inventory['transformers'])
        if inventory['peft'] is None:
            with self.assertRaisesRegex(PipelineError,'Thiếu dependency'):require_environment(inventory)
        bad=deepcopy(inventory);bad['torch']='unverified'
        with self.assertRaisesRegex(PipelineError,'khác pin'):require_environment(bad)

    def test_audit_all_groups_directions_and_no_input_mutation(self):
        before=deepcopy(self.train)
        report=audit_tokens(self.train,self.tokenizer,binding=self.binding)
        self.assertEqual(report['directed_examples'],12)
        self.assertEqual(len(report['coverage']),6)
        self.assertEqual(report['truncated_examples'],0)
        self.assertEqual(self.train,before)
        require_audit(report,self.train,self.binding,64,64)
        with self.assertRaises(PipelineError):require_audit(report,self.train,self.binding,1,64)
        with self.assertRaises(PipelineError):audit_tokens(self.train,self.tokenizer,binding={'split':'test'})

    def test_audit_cannot_be_reused_for_other_data_or_tokenizer(self):
        report=audit_tokens(self.train,self.tokenizer,binding=self.binding)
        changed=deepcopy(self.train);changed[0]['target']+=' GIẢ'
        for rows,bind in ((changed,self.binding),(self.train,{**self.binding,'tokenizer_fixture':'changed'})):
            with self.assertRaises(PipelineError):require_audit(report,rows,bind,64,64)

    def test_collator_dynamic_padding_minus100_and_no_metadata_in_model(self):
        rows=deepcopy(self.train[:2]);rows[0]['target']='vi: GIẢ';rows[1]['target']='en: SYNTHETIC SYNTHETIC SYNTHETIC'
        batch=self.collator(rows)
        self.assertEqual(set(batch),{'input_ids','attention_mask','labels'})
        self.assertTrue((batch['labels'][0]==-100).any())
        self.assertTrue(torch.isfinite(self.new_model()(**batch).loss))
        self.assertEqual(batch['labels'][1,-1].item(),self.tokenizer.eos_token_id)
        limited=Seq2SeqCollator(self.tokenizer,source_limit=1,target_limit=1)
        with self.assertRaisesRegex(PipelineError,'không truncate'):limited(rows)

    def test_reader_to_tiny_t5_tail_resume_validation_preserves_tensor_rng_coverage(self):
        full=self.runner('full');full.run()
        partial=self.runner('resumed',observer=lambda r,s:r.pause() if s['micro_batches']==9 else None)
        state=partial.run()
        self.assertEqual((state['micro_batches'],state['optimizer_step']),(12,2))
        self.assertEqual(state['validation_epochs'],[])
        resumed=self.runner('resumed');final=resumed.run(resume=True)
        self.assertEqual(final['validation_epochs'],[1,2])
        self.assertEqual(final['micro_batches'],24)
        self.assertEqual(final['optimizer_step'],4)
        from phase02.test_runner import Phase02RunnerTests
        compare=Phase02RunnerTests()
        for key in ('adapter_weights','optimizer','scheduler','rng'):
            compare.assert_tree_equal(load_tensors(full.engine.capture()[key]),load_tensors(resumed.engine.capture()[key]))
        for name in ('full','resumed'):
            reports=list((self.root/name/'evaluation').glob('*/report.json'))
            self.assertEqual(len(reports),2)
            for report in reports:
                value=json.loads(report.read_bytes())
                self.assertEqual(value['count'],6)
                self.assertEqual(set(value['metrics']),{'en_to_vi','vi_to_en'})
                self.assertIn('nw:2',value['metrics']['en_to_vi']['all']['signatures']['chrf++'])

    def test_validation_pause_leaves_no_complete_artifact_and_restores_model_mode(self):
        model=self.new_model();model.train()
        output=self.root/'validation-paused'
        with self.assertRaises(ValidationPaused):
            evaluate_validation(model,self.tokenizer,self.collator,self.validation,output_dir=output,
                binding={'split':'validation'},decoding=self.decoding,metric_config=self.metrics,should_pause=lambda:True)
        self.assertFalse(output.exists());self.assertTrue(model.training)

    def test_pause_during_validation_resumes_validation_without_retraining_epoch(self):
        full=self.runner('val-full');full.run()
        first=self.runner('val-paused')
        def interrupted(runner):
            def should_pause():
                runner._poll_pause();return runner.pause_requested
            return evaluate_validation(runner.engine.model,self.tokenizer,self.collator,self.validation,
                output_dir=runner.workspace.path('evaluation/epoch-1'),
                binding={'split':'validation','fixture':'local-T5','checkpoint':runner.state['last_checkpoint']},
                decoding=self.decoding,metric_config=self.metrics,should_pause=should_pause,
                on_progress=lambda done,total:runner.pause() if done==1 else None)
        first.epoch_callback=interrupted
        paused=first.run()
        self.assertEqual(paused['status'],'paused');self.assertEqual(paused['micro_batches'],12)
        self.assertEqual(paused['validation_epochs'],[])
        final=self.runner('val-paused');state=final.run(resume=True)
        self.assertEqual((state['micro_batches'],state['optimizer_step'],state['validation_epochs']),(24,4,[1,2]))
        for key,value in full.engine.model.state_dict().items():
            self.assertTrue(torch.equal(value,final.engine.model.state_dict()[key]))

    def test_validation_artifact_metrics_signatures_replay_and_conflict(self):
        model=self.new_model();output=self.root/'validation-completed'
        options=dict(output_dir=output,binding={'split':'validation','fixture':True},decoding=self.decoding,metric_config=self.metrics)
        first=evaluate_validation(model,self.tokenizer,self.collator,self.validation,**options)
        with patch.object(model,'generate',side_effect=AssertionError('Không sinh lại output đã pin')):
            self.assertEqual(evaluate_validation(model,self.tokenizer,self.collator,self.validation,**options),first)
        report=json.loads((output/'report.json').read_bytes())
        for direction in ('en_to_vi','vi_to_en'):
            self.assertEqual(report['metrics'][direction]['all']['count'],3)
            for group in ('general','it_communication','it_technical'):
                self.assertEqual(report['metrics'][direction][group]['count'],1)
                self.assertIn('version:',report['metrics'][direction][group]['signatures']['bleu'])
        (output/'predictions.jsonl').write_bytes(b'tamper')
        with self.assertRaisesRegex(PipelineError,'hash'):evaluate_validation(model,self.tokenizer,self.collator,self.validation,**options)
        from core9.phase02.validation import read_validation_artifact
        with self.assertRaisesRegex(PipelineError,'hash'):
            read_validation_artifact(output,expected_report_sha256=first['report_sha256'])

    def test_validation_reference_is_not_limited_by_training_label_cap(self):
        collator=Seq2SeqCollator(self.tokenizer,source_limit=64,target_limit=1)
        output=self.root/'long-reference'
        evaluate_validation(self.new_model(),self.tokenizer,collator,self.validation,output_dir=output,
            binding={'split':'validation'},decoding=self.decoding,metric_config=self.metrics)
        rows=[json.loads(line) for line in (output/'predictions.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(rows[0]['reference'],remove_prefix(self.validation[0]['target'],'vi'))

    def test_selected_one_epoch_and_reference_two_epoch_have_distinct_schedules(self):
        from core9.phase02.configuration import training_arithmetic
        counts={'train':{'general':23813,'it_communication':23997,'it_technical':23981},
                'validation':{'general':1334,'it_communication':1333,'it_technical':1333},
                'test':{'general':1333,'it_communication':1334,'it_technical':1333}}
        result=training_arithmetic(self.config,counts)
        self.assertEqual(result['conditional_max_updates'],17948)
        self.assertEqual(result['tail_directed_examples'],6)
        two=deepcopy(self.config);two['training']['max_epochs']=2
        self.assertEqual(training_arithmetic(two,counts)['conditional_max_updates'],35896)
        self.assertEqual(self.config['training']['max_epochs'],1)

    def test_baseline_must_cover_full_validation_and_keep_report_checksum(self):
        from core9.phase02.backend import require_baseline, _validation_binding
        config=deepcopy(self.config);config['evaluation']=deepcopy(self.metrics)
        config['evaluation']['decoding']=self.decoding
        runner=self.runner('baseline-artifact',callback=False)
        out=runner.workspace.path('evaluation/validation/baseline')
        evaluate_validation(self.new_model(),self.tokenizer,self.collator,self.validation,output_dir=out,
            binding=_validation_binding(config,'pretrained'),decoding=self.decoding,metric_config=config['evaluation'])
        require_baseline(runner.workspace,config,self.validation)
        with self.assertRaisesRegex(PipelineError,'toàn validation'):
            require_baseline(runner.workspace,config,self.validation[:-2])
        report=json.loads((out/'report.json').read_bytes());report['count']=1
        (out/'report.json').write_bytes(canonical(report))
        with self.assertRaises(PipelineError):require_baseline(runner.workspace,config,self.validation)

    def test_simulated_amp_skip_cannot_advance_scheduler_or_publish_checkpoint(self):
        from core9.phase02.synthetic import make_fixture_runner
        path=self.root/'amp-skip';path.mkdir()
        scaler=torch.amp.GradScaler('cpu',init_scale=128)
        settings={'schema_version':1,'mode':'synthetic_cpu','epochs':1,'accumulation':2,
                  'checkpoint_updates':1,'logging_updates':1,'seed':42,'data_seed':42}
        runner=make_fixture_runner(path,settings,scaler=scaler,console=io.StringIO())
        with patch.object(scaler,'step',return_value=None),self.assertRaisesRegex(PipelineError,'bỏ bước'):
            runner.run()
        self.assertEqual(runner.state['optimizer_step'],0)
        self.assertEqual(runner.engine.scheduler.last_epoch,0)
        self.assertEqual(runner.store.load_latest()[1]['cursor']['optimizer_step'],0)

    def test_review_ids_pin_full_groups_directions_and_reject_drift(self):
        from core9.phase02.backend import require_review_ids
        config=deepcopy(self.config)
        with self.assertRaisesRegex(PipelineError,'Chưa pin'):require_review_ids(self.root,config,self.validation)
        ref='artifacts/phase02/review.json';path=self.root/ref
        ids=[s['sample_id'] for s in self.validation]
        def pin(selected):
            raw=canonical({'schema_version':1,'kind':'phase02-validation-review','sample_ids':selected})
            path.write_bytes(raw);config['evaluation'].update(review_ids_ref=ref,review_ids_sha256=byte_hash(raw))
        pin(ids);self.assertEqual(require_review_ids(self.root,config,self.validation)['sample_ids'],ids)
        for bad in ([],ids+[ids[0]],['outside'],ids[:-1],ids[:2]):
            pin(bad)
            with self.assertRaises(PipelineError):require_review_ids(self.root,config,self.validation)
        pin(ids);path.write_bytes(path.read_bytes()+b' ')
        with self.assertRaisesRegex(PipelineError,'hash'):require_review_ids(self.root,config,self.validation)

    def test_preflight_metadata_or_cpu_flag_cannot_open_gpu_gate(self):
        from core9.phase02.preflight import require_gpu_preflight
        with patch.object(Path,'open',side_effect=AssertionError('No I/O')):
            with self.assertRaisesRegex(PipelineError,'Chưa pin'):require_gpu_preflight(self.root,self.config,None,None)
        report={'schema_version':1,'kind':'phase02-gpu-preflight','status':'passed','config_sha256':digest(self.config),
            'dataset_manifest_sha256':self.config['dataset']['manifest_sha256'],'device':'cpu',
            'audit_ref':'artifacts/phase02/missing-audit.json','audit_sha256':'1'*64,'run_id':'fake',
            'engine_identity_sha256':'2'*64,'checkpoint':{},'selected_train_ids':[],
            'generation_predictions_sha256':'3'*64,'train_generation_probe_examples':1,
            'checks':{k:True for k in ('finite_updates','checkpoint_reload_exact','resume_followup_update','generation_probe')},
            'peak_allocated_bytes':1,'peak_reserved_bytes':1,'checkpoint_file_bytes':1,'probe_wall_seconds':1,
            'throughput_benchmark':False,'teacher_trained':False}
        report['content_sha256']=digest(report);raw=canonical(report)
        ref='artifacts/phase02/fake-preflight.json';(self.root/ref).write_bytes(raw)
        with patch.object(torch.cuda,'get_device_properties',side_effect=AssertionError('Không query GPU')):
            with self.assertRaisesRegex(PipelineError,'scope/config/dataset/device'):
                require_gpu_preflight(self.root,self.config,ref,byte_hash(raw))
            with self.assertRaisesRegex(PipelineError,'byte hash'):
                require_gpu_preflight(self.root,self.config,ref,'0'*64)

    def test_new_preflight_and_train_cli_stay_closed_before_any_io(self):
        import contextlib
        for command,extra in [('preflight',['--output-ref','artifacts/phase02/probe.json']),
                              ('train',['--preflight-ref','artifacts/phase02/probe.json','--preflight-sha256','0'*64])]:
            out=io.StringIO()
            with contextlib.redirect_stdout(out),patch.object(Path,'open',side_effect=AssertionError('No config/data/model')):
                code=main([command,'--config','missing.json','--project-root',str(self.root),'--run-id','probe',
                           '--audit-ref','artifacts/phase02/audit.json','--audit-sha256','0'*64,*extra])
            self.assertEqual(code,2);self.assertIn('EXECUTION_DISABLED',out.getvalue())

    def test_snapshot_rejects_indirect_shard_and_tokenizer_file_escape(self):
        from transformers import AutoTokenizer
        def repin():
            self.manifest['files']={p.relative_to(self.root).as_posix():{'sha256':file_sha256(p),'bytes':p.stat().st_size}
                for folder in (self.model_dir,self.token_dir) for p in folder.iterdir() if p.is_file()}
            raw=canonical(self.manifest);(self.folder/'manifest.json').write_bytes(raw)
            self.pin['artifact_manifest_sha256']=byte_hash(raw)
        index=self.model_dir/'model.safetensors.index.json'
        index.write_bytes(canonical({'weight_map':{'shared.weight':'../outside.safetensors'}}));repin()
        with patch.object(AutoTokenizer,'from_pretrained',side_effect=AssertionError('Không gọi HF trước kiểm path')):
            with self.assertRaises(ValueError):load_tokenizer(self.root,{'model':self.pin})
        index.unlink()
        path=self.token_dir/'tokenizer_config.json';value=json.loads(path.read_bytes())
        value['tokenizer_file']=str(self.root/'outside-tokenizer.json');path.write_bytes(canonical(value));repin()
        with patch.object(AutoTokenizer,'from_pretrained',side_effect=AssertionError('Không gọi HF trước kiểm path')):
            with self.assertRaises(ValueError):load_tokenizer(self.root,{'model':self.pin})
        value.pop('tokenizer_file',None)
        value['fast_tokenizer_files']=['../../outside-tokenizer.json'];path.write_bytes(canonical(value));repin()
        with patch.object(AutoTokenizer,'from_pretrained',side_effect=AssertionError('Không gọi HF trước kiểm path')):
            with self.assertRaises(ValueError):load_tokenizer(self.root,{'model':self.pin})

    def test_forced_eos_at_generation_limit_is_not_accepted_as_complete(self):
        model=self.new_model();model.generation_config.forced_eos_token_id=1
        with torch.no_grad():
            model.lm_head.weight.zero_();model.lm_head.weight[0,0]=4
        output=self.root/'forced-eos-cap'
        with self.assertRaisesRegex(PipelineError,'chạm trần'):
            evaluate_validation(model,self.tokenizer,self.collator,self.validation,output_dir=output,
                binding={'split':'validation'},decoding=self.decoding,
                metric_config={**self.metrics,'cap_hit_policy':'stop'})
        self.assertFalse(output.exists())

    def test_record_cap_scores_all_rows_and_verifies_flag_statistics(self):
        from core9.phase02.validation import read_validation_artifact
        model=self.new_model()
        with torch.no_grad():
            model.lm_head.weight.zero_();model.lm_head.weight[0,0]=4
        output=self.root/'record-cap'
        result=evaluate_validation(model,self.tokenizer,self.collator,self.validation,output_dir=output,
            binding={'split':'validation'},decoding=self.decoding,
            metric_config={**self.metrics,'cap_hit_policy':'record_and_score'})
        report,_=read_validation_artifact(output)
        rows=[json.loads(line) for line in (output/'predictions.jsonl').read_bytes().splitlines()]
        self.assertEqual((result['count'],result['cap_hits']),(6,6))
        self.assertEqual({row['sample_id'] for row in rows},{row['sample_id'] for row in self.validation})
        self.assertTrue(all(row['cap_hit'] and not row['eos_found'] and row['generated_tokens']==6 for row in rows))
        self.assertEqual(report['generation_statistics']['without_eos'],6)
        for direction in ('en_to_vi','vi_to_en'):
            self.assertEqual(report['metrics'][direction]['all']['count'],3)
            for group in ('general','it_communication','it_technical'):
                self.assertEqual(report['metrics'][direction][group]['count'],1)
                self.assertEqual(report['generation_statistics']['by_direction'][direction][group]['cap_hits'],1)
        original_statistics=deepcopy(report['generation_statistics'])
        report['generation_statistics']['cap_hits']=0
        report.pop('content_sha256',None);report['content_sha256']=digest(report)
        (output/'report.json').write_bytes(canonical(report))
        with self.assertRaisesRegex(PipelineError,'generation statistics'):
            read_validation_artifact(output)
        report['generation_statistics']=original_statistics
        report['metrics']['en_to_vi']['all']['count']=0
        report.pop('content_sha256',None);report['content_sha256']=digest(report)
        (output/'report.json').write_bytes(canonical(report))
        with self.assertRaisesRegex(PipelineError,'metric counts'):
            read_validation_artifact(output)

    def test_record_cap_does_not_swallow_runtime_or_missing_eos_errors(self):
        metrics={**self.metrics,'cap_hit_policy':'record_and_score'}
        model=self.new_model();output=self.root/'record-runtime-error'
        with patch.object(model,'generate',side_effect=RuntimeError('Simulated OOM')):
            with self.assertRaisesRegex(RuntimeError,'Simulated OOM'):
                evaluate_validation(model,self.tokenizer,self.collator,self.validation,output_dir=output,
                    binding={'split':'validation'},decoding=self.decoding,metric_config=metrics)
        self.assertFalse(output.exists())
        output=self.root/'record-no-eos-below-cap'
        with patch.object(model,'generate',return_value=torch.tensor([[0,5]])):
            with self.assertRaisesRegex(PipelineError,'chưa EOS'):
                evaluate_validation(model,self.tokenizer,self.collator,self.validation,output_dir=output,
                    binding={'split':'validation'},decoding=self.decoding,metric_config=metrics)
        self.assertFalse(output.exists())

    def test_preflight_prepare_routes_only_train_before_model_loader(self):
        # Chỉ kiểm routing với loader dừng bằng sentinel; không nhận là GPU/PEFT đã chạy.
        from core9.phase02 import backend
        from core9.phase01.storage import SyntheticWorkspace
        config=deepcopy(self.config);config['training'].update(source_max_tokens=64,target_max_tokens=64)
        rows=translation_examples(load_split(self.root,config,split='train',usage='preflight')['records'])
        report=audit_tokens(rows,self.tokenizer,binding=backend.audit_binding(config))
        ref='artifacts/phase02/routing-audit.json';raw=canonical(report);(self.root/ref).write_bytes(raw)
        folder=self.root/'routing';folder.mkdir();workspace=SyntheticWorkspace(folder)
        with patch.object(backend,'_ready'),patch.object(backend,'load_split',wraps=backend.load_split) as loader, \
                patch.object(backend,'load_tokenizer',return_value=(self.tokenizer,None)), \
                patch.object(backend,'load_teacher',side_effect=RuntimeError('STOP_BEFORE_MODEL')):
            with self.assertRaisesRegex(RuntimeError,'STOP_BEFORE_MODEL'):
                backend.prepare_runner(self.root,config,run_id='routing',audit_ref=ref,audit_sha256=byte_hash(raw),
                    execute=True,workspace=workspace,purpose='gpu_preflight',probe_ids=[r['sample_id'] for r in rows[:8]])
        self.assertTrue(loader.call_args_list)
        self.assertTrue(all(c.kwargs['split']=='train' and c.kwargs['usage']=='preflight' for c in loader.call_args_list))

    def test_test_evaluator_gate_precedes_io_and_generation(self):
        with patch.object(Path,'open',side_effect=AssertionError('Không I/O test')):
            with self.assertRaisesRegex(PipelineError,'test đóng'):
                evaluate_validation(None,None,None,[],output_dir='forbidden',binding={'split':'test'},
                                    decoding=self.decoding,metric_config=self.metrics)

    def test_prefix_policy_and_metric_version(self):
        self.assertEqual(remove_prefix('vi: GIẢ  LẬP','vi'),'GIẢ  LẬP')
        self.assertEqual(remove_prefix('x vi: GIẢ','vi'),'x vi: GIẢ')
        self.assertEqual(remove_prefix('en: x','vi'),'en: x')
        with self.assertRaisesRegex(PipelineError,'khác pin'):
            corpus_metrics([], {**self.metrics,'sacrebleu_version':'unknown'})

    def test_backend_permission_guard_and_cli_before_config_data_io(self):
        with patch.object(Path,'open',side_effect=AssertionError('Chưa cấp phép')):
            with self.assertRaisesRegex(PipelineError,'EXECUTION_DISABLED'):execution_guard({},False)
            import contextlib
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                code=main(['audit','--project-root',str(self.root),'--config','missing.json','--output-ref','artifacts/phase02/audit.json'])
            self.assertEqual(code,2);self.assertIn('EXECUTION_DISABLED',out.getvalue())
        with self.assertRaisesRegex(PipelineError,'EXECUTION_DISABLED'):execution_guard(self.config,True)


if __name__=='__main__':unittest.main()
