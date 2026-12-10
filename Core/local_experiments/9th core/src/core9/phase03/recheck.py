"""Read-only audit of an externally pinned completed handoff, never resume a job."""
import argparse
import json
from pathlib import Path

from core9.phase01.storage import digest
from .code_transition import REGISTRATION, code_files, read_audit
from .runner import Phase3Runner
from .workspace import file_hash, json_file, need, safe_path


class _FrozenEvidenceReader(Phase3Runner):
    def __init__(self, root, config, handoff_pin):
        super().__init__(root, config)
        need(not self.ws.path('.writer').exists(), 'Writer đang chạy')
        ref = self.ws.root.relative_to(self.root).as_posix()+'/handoff/phase04-handoff.json'
        need(set(handoff_pin) == {'ref','sha256'} and handoff_pin['ref'] == ref
             and file_hash(safe_path(self.root,ref)) == handoff_pin['sha256'], 'Handoff Phase4 khác pin ngoài')
        self.manifest = json_file(safe_path(self.root,ref))
        self.frozen_record = self.ws.pinned(self.manifest['freeze'])
        self.frozen_source = self.frozen_record['code_files']
        need(self.manifest['freeze']['ref'] == 'release/freeze.json'
             and self.frozen_record['config'] == config
             and digest(self.frozen_source) == self.frozen_record['binding']['code_sha256'], 'Freeze khác config/source pin')
        expected = self.binding({'handoff_pin':config['teacher_handoff']})
        need(type(self.manifest.get('schema_version')) is int and self.manifest['schema_version'] == 1
             and self.manifest.get('kind') == 'phase04-student-handoff'
             and self.manifest['binding'] == expected
             and self.frozen_record['binding'] == expected
             and self.manifest['model_ref'] == self.ws.root.relative_to(self.root).as_posix()+'/candidate'
             and self.manifest['portable'] is False and self.manifest['quality_evaluated'] is True
             and self.manifest['quality_accepted_by_owner'] is True
             and self.manifest['teacher_generated_training_labels'] is False
             and self.manifest['glossary_role'] == 'independent-lookup-on-output-B'
             and self.manifest['thresholds'] is None, 'Handoff sai schema/binding/phạm vi')

    def code_pins(self):
        return self.frozen_source

    def run(self, *args, **kwargs):
        raise ValueError('Reader bằng chứng chỉ đọc; không chạy/resume stage')

    def checked_report(self, ref, kind, h):
        report = self.ws.pinned(self.ws.pin(ref)); expected = self.binding(h)
        matches = report.get('binding') == expected
        if not matches and ref == 'verification/report.json':
            pin = self.frozen_record['evidence'].get('loader_code_transition')
            need(pin is not None and pin['ref'] == REGISTRATION, 'Thiếu pin chuyển loader trong freeze')
            registration = self.ws.pinned(pin)
            need(type(registration.get('schema_version')) is int and registration['schema_version'] == 1
                 and registration.get('kind') == 'phase03-code-transition-registration'
                 and registration['run_id'] == self.ws.run_id, 'Sai registration loader')
            audit = read_audit(self.ws,registration['audit'],expected,source_files=self.frozen_source)
            matches = report.get('binding') == {**expected,'code_sha256':audit['before_code_sha256']}
        need(type(report.get('schema_version')) is int and report['schema_version'] == 1
             and report.get('kind') == kind and matches, 'Bằng chứng sai schema/run/config/code/model: '+ref)
        return report


def recheck_handoff(root, config, handoff_pin):
    reader = _FrozenEvidenceReader(root,config,handoff_pin)
    h = reader.handoff(); frozen = reader.frozen(h); test = reader.test_gate(h)
    manifest = reader.manifest
    refs = {'test':'test/report.json','test_comparison':'test/comparison.json',
            'decision':'handoff/decision.json','glossary':'lookup/package.json'}
    for key,ref in refs.items():
        need(manifest[key] == reader.ws.pin(ref), 'Handoff đổi pin: '+key)
    need(manifest['history'] == h['history'], 'Handoff khác history nguồn')
    decision = json_file(reader.ws.path('handoff/decision.json'),checked=False)
    need(type(decision.get('schema_version')) is int and decision['schema_version'] == 1
         and decision['decision'] == 'handoff-A-10-10' and decision['test_report'] == manifest['test']
         and isinstance(decision['reason'],str) and decision['reason'].strip()
         and decision['limitations'] == manifest['limitations'], 'Quyết định bàn giao khác manifest/test')
    for ref in ('benchmark-teacher/report.json','benchmark-a/report.json'):
        report = reader.checked_report(ref,'phase03-resource-report',h)
        reader.resource_gate(report,h)
    lookup = reader.checked_report('lookup/report.json','phase03-lookup-report',h)
    need(lookup['package_file_sha256'] == file_hash(reader.ws.path('lookup/package.json'))
         and lookup['matches_sha256'] == file_hash(reader.ws.path('lookup/matches.jsonl')), 'Lookup bundle/matches khác report')
    return {'kind':'phase03-read-only-recheck','run_id':reader.ws.run_id,'handoff':handoff_pin,
            'historical_code_sha256':digest(reader.frozen_source),'current_code_sha256':digest(code_files()),
            'historical_code_binding_verified':True,'historical_source_bytes_verified':False,
            'source_verification_scope':'freeze metadata only; source archive bytes require a separate check',
            'resume_authorized':False,'model_loaded':False,
            'validation_count':reader.validation_gate(h)['count'],'test_count':test['count'],
            'freeze_evidence_pins':len(frozen['evidence']),'metrics_statistics_resources_recomputed':True}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project-root',default=str(Path(__file__).resolve().parents[3]))
    p.add_argument('--config',default='configs/phase03/candidate-a.json')
    p.add_argument('--handoff-ref',required=True)
    p.add_argument('--handoff-sha256',required=True)
    args = p.parse_args(argv)
    try:
        config = json_file(safe_path(args.project_root,args.config),checked=False)
        result = recheck_handoff(args.project_root,config,{'ref':args.handoff_ref,'sha256':args.handoff_sha256})
        print(json.dumps(result,ensure_ascii=False,sort_keys=True)); return 0
    except Exception as error:
        print(f'{type(error).__name__}: {error}'); return 2


if __name__ == '__main__':
    raise SystemExit(main())
