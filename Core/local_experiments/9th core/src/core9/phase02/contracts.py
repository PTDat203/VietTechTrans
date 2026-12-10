"""Metadata validation only. Does not load tensors, verify files or authorize a job."""

from core9.phase01.storage import PipelineError, exact_shape, integer, text
from .configuration import DIRECTIONS, relative_ref, revision, sha256


RESUME_FILE_ROLES = (
    "adapter_weights", "adapter_config", "optimizer", "scheduler", "scaler",
    "rng", "sampler", "progress", "run_config",
)
BINDING_FIELDS = ("base_revision", "tokenizer_revision", "run_config_sha256", "dataset_manifest_sha256")
COMPARISON_POLICY = 'report-differences-no-exact-gate-v1'
RELEASE_DECISION_REF = 'configs/phase02/merged-release.json'
TEST_SOURCE_PROTOCOL = 'source-v2'
TEST_SOURCE_POLICY_REF = 'configs/phase02/test-source-v2.json'


def validate_test_source_policy(value):
    exact_shape(value, ('schema_version', 'kind', 'protocol', 'binding', 'source_max_tokens',
                        'truncation', 'add_special_tokens', 'models', 'audit'), 'test source policy')
    if (type(value['schema_version']) is not int or value['schema_version'] != 1
            or value['kind'] != 'phase02-test-source-policy' or value['protocol'] != TEST_SOURCE_PROTOCOL
            or value['truncation'] is not False or value['add_special_tokens'] is not True
            or value['models'] != ['baseline', 'merged']):
        raise PipelineError('Test policy phải giữ nguyên câu, hai model cùng policy source-v2')
    integer(value['source_max_tokens'], 'test.source_max_tokens', 1)
    exact_shape(value['audit'], ('ref', 'sha256'), 'test source audit pin')
    relative_ref(value['audit']['ref'], 'audit.ref'); sha256(value['audit']['sha256'], 'audit.sha256')


def validate_test_source_freeze(value):
    exact_shape(value, ('schema_version', 'kind', 'protocol', 'run_id', 'release_variant',
                        'teacher_freeze', 'source_policy', 'source_audit', 'source_max_tokens',
                        'examples_sha256', 'directed_examples', 'decoding_sha256', 'metric_config_sha256'),
                'test source freeze')
    if (type(value['schema_version']) is not int or value['schema_version'] != 3
            or value['kind'] != 'teacher_test_freeze' or value['protocol'] != TEST_SOURCE_PROTOCOL
            or value['release_variant'] != 'original'):
        raise PipelineError('Test freeze3 phải giữ teacher original và source-v2')
    text(value['run_id'], 'test freeze.run_id')
    for key, expected in (('teacher_freeze', 'release/freeze.json'), ('source_policy', TEST_SOURCE_POLICY_REF),
                          ('source_audit', None)):
        exact_shape(value[key], ('ref', 'sha256'), key)
        relative_ref(value[key]['ref'], key + '.ref'); sha256(value[key]['sha256'], key + '.sha256')
        if expected and value[key]['ref'] != expected:
            raise PipelineError('Test freeze sai ref/nhánh: ' + key)
    for key in ('source_max_tokens', 'directed_examples'): integer(value[key], key, 1)
    for key in ('examples_sha256', 'decoding_sha256', 'metric_config_sha256'): sha256(value[key], key)


def validate_release_decision(value):
    """Quyết định chủ dự án tại config tin cậy; không tự chọn theo metric."""
    pins = ('selection', 'artifact', 'reference_validation', 'merged_validation', 'legacy_verification')
    exact_shape(value, ('schema_version', 'kind', 'run_id', 'release_variant', 'policy',
                        'decision', 'config_sha256', 'authority', *pins), 'release decision')
    if (type(value['schema_version']) is not int or value['schema_version'] != 1
            or value['kind'] != 'phase02-merged-release-decision'
            or value['release_variant'] != 'original' or value['policy'] != COMPARISON_POLICY
            or value['decision'] != 'use-selected-merged'):
        raise PipelineError('Quyết định release phải chọn merged original theo policy báo chênh lệch')
    text(value['run_id'], 'decision.run_id')
    sha256(value['config_sha256'], 'decision.config_sha256')
    exact_shape(value['authority'], ('kind', 'date', 'reason'), 'decision.authority')
    if value['authority']['kind'] != 'project-owner':
        raise PipelineError('Cần quyết định của chủ dự án')
    from datetime import date
    text(value['authority']['date'], 'decision.date')
    date.fromisoformat(value['authority']['date'])
    text(value['authority']['reason'], 'decision.reason')
    for key in pins:
        exact_shape(value[key], ('ref', 'sha256'), 'decision.' + key)
        relative_ref(value[key]['ref'], key + '.ref')
        sha256(value[key]['sha256'], key + '.sha256')


def validate_resume_manifest(manifest, expected_binding):
    """Reject incomplete/wrong-run metadata; actual reader must hash files before resume."""
    exact_shape(expected_binding, ("run_id", *BINDING_FIELDS), "expected resume binding")
    text(expected_binding["run_id"], "run_id")
    for field in BINDING_FIELDS:
        check = revision if field.endswith("revision") else sha256
        check(expected_binding[field], field)
    exact_shape(manifest, ("schema_version", "kind", "completed", "binding", "cursor", "files"), "resume manifest")
    if (type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
            or manifest["kind"] != "training_resume" or manifest["completed"] is not True):
        raise PipelineError("Only completed training_resume manifests are eligible")
    if manifest["binding"] != expected_binding:
        raise PipelineError("Resume binding mismatch; no repin/reset")
    cursor = manifest["cursor"]
    exact_shape(cursor, ("epoch_index", "optimizer_step", "next_sample_index", "accumulation_step"), "cursor")
    for key, value in cursor.items():
        integer(value, f"cursor.{key}")
    if cursor["accumulation_step"] != 0:
        raise PipelineError("Cannot resume a checkpoint inside gradient accumulation")
    exact_shape(manifest["files"], RESUME_FILE_ROLES, "resume files")
    for role, artifact in manifest["files"].items():
        exact_shape(artifact, ("ref", "sha256"), role)
        relative_ref(artifact["ref"], f"{role}.ref")
        sha256(artifact["sha256"], f"{role}.sha256")


def validate_test_gate(freeze):
    """Chỉ metadata; reader phải kiểm file/hash/evidence thật trước khi mở test.

    Schema1 giữ để đọc lịch sử exact, không tự cấp quyền test ở runtime mới.
    Schema2 liên kết quyết định original và báo chênh lệch, không ngưỡng chất lượng.
    """
    if freeze.get('kind') == 'teacher_test_freeze':
        validate_test_source_freeze(freeze)
        return  # Chỉ metadata; runtime còn phải kiểm parent freeze2 và files thật.
    identities = ("selected_adapter_sha256", "merged_artifact_sha256", "tokenizer_artifact_sha256",
                  "inference_config_sha256", "metric_config_sha256")
    version = freeze.get('schema_version')
    extra = ('release_variant', 'policy', 'release_decision', 'merge_comparison') if version == 2 else ()
    exact_shape(freeze, ("schema_version", "kind", "run_id", "base_revision", "directions",
                         *identities, "validation_verification", *extra), "teacher freeze")
    if (type(version) is not int or version not in (1, 2)
            or freeze["kind"] != "teacher_merged_freeze"):
        raise PipelineError("Test requires a merged teacher freeze record")
    text(freeze["run_id"], "run_id")
    revision(freeze["base_revision"], "base_revision")
    if freeze["directions"] != list(DIRECTIONS):
        raise PipelineError("A single frozen teacher must cover both directions")
    for field in identities:
        sha256(freeze[field], field)
    proof = freeze["validation_verification"]
    exact_shape(proof, ("split", "status", "run_id", "base_revision", "report_sha256", *identities), "validation verification")
    status = 'compared' if version == 2 else 'accepted'
    if proof["split"] != "validation" or proof["status"] != status:
        raise PipelineError('Freeze cần bằng chứng validation đúng schema/status')
    if version == 2:
        if freeze['release_variant'] != 'original' or freeze['policy'] != COMPARISON_POLICY:
            raise PipelineError('Freeze chỉ dùng original theo quyết định hiện hành')
        for key, ref in (('release_decision', RELEASE_DECISION_REF),
                         ('merge_comparison', 'release/merge-comparison.json')):
            exact_shape(freeze[key], ('ref', 'sha256'), key)
            if freeze[key]['ref'] != ref:
                raise PipelineError('Freeze sai nhánh/ref: ' + key)
            sha256(freeze[key]['sha256'], key + '.sha256')
    sha256(proof["report_sha256"], "validation report hash")
    if any(proof[field] != freeze[field] for field in (*identities, "run_id", "base_revision")):
        raise PipelineError("Freeze differs from the teacher/config validated after merge")
