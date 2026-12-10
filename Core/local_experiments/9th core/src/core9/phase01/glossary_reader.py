"""Reader glossary đã sửa và binding cho cập nhật tiếp; không gọi model."""

from copy import deepcopy
from pathlib import Path
import re

from .glossary_package import (_json, _load_package, _path, _read_context, _sha, term_key)
from .glossary_revision import read_revision
from .holdout_reader import _safe_path
from .storage import PipelineError, checked_document, digest, exact_shape, integer


DEFAULT_BINDING = 'configs/phase01/active_glossary.json'


def attach_revision(ctx, binding_ref):
    """Binding tường minh; nguồn bất biến, output cập nhật ở nhánh riêng."""
    if _path(ctx, '.writer').exists():
        raise PipelineError('Writer glossary đang chạy; chưa đọc package')
    path = _safe_path(ctx['root'], binding_ref, prefix='configs/phase01')
    binding = _json(path.read_bytes())
    exact_shape(binding, ('schema_version','session_ref','package_ref','package_sha256',
                         'package_file_sha256','update_ref'), 'active glossary binding')
    integer(binding['schema_version'], 'binding schema', 1)
    if binding['schema_version'] != 1 or binding['session_ref'] != ctx['session']:
        raise PipelineError('Binding khác phiên glossary')
    payload, correction, history, seen_pairs = read_revision(ctx,
        package_ref=binding['package_ref'],package_sha256=binding['package_sha256'],
        package_file_sha256=binding['package_file_sha256'])
    expected = f"{ctx['session']}/updates/{payload['revision']}"
    if binding['update_ref'] != expected:
        raise PipelineError('Output phải là updates/<revision>, không ghi base hoặc correction')
    _safe_path(ctx['root'], expected, prefix=ctx['session']+'/updates')
    blocked = {term_key(d['language'],d['term']) for d in correction['decisions'] if d['action']=='remove'}
    return {**ctx,'storage_ref':expected,'seed':{'binding':deepcopy(binding),
        'entries':payload['entries'],'history':history,'seen_pairs':seen_pairs,'blocked_keys':blocked}}


def read_glossary(project_root, *, session_ref, binding_ref=DEFAULT_BINDING):
    """Chỉ đọc bản sửa/chuỗi cập nhật đã kiểm; không execute/action/writer/output."""
    root = Path(project_root).absolute()
    if not isinstance(session_ref,str) or not re.fullmatch(r'data/glossary/[A-Za-z0-9][A-Za-z0-9_-]{0,63}',session_ref):
        raise PipelineError('Cần phiên glossary local rõ ràng')
    writer = _safe_path(root, session_ref+'/.writer', prefix=session_ref)
    if writer.exists():
        raise PipelineError('Writer glossary đang chạy; chưa đọc nguồn/package')
    ctx = attach_revision(_read_context(root,session_ref),binding_ref)
    if writer.exists():
        raise PipelineError('Writer glossary đang chạy; chưa đọc package cập nhật')
    current = _path(ctx,'package.json')
    before = current.read_bytes() if current.exists() else None
    entries, history, _ = _load_package(ctx)
    after = current.read_bytes() if current.exists() else None
    if writer.exists() or before != after:
        raise PipelineError('Package đổi trong khi đọc; chưa trả kết quả, chờ writer đóng')
    if after is not None:
        ref = current.relative_to(root).as_posix();raw = after
        payload = checked_document(_json(raw))
        sha = digest(payload);file_sha = _sha(raw)
    else:
        ref = ctx['seed']['binding']['package_ref']
        sha = ctx['seed']['binding']['package_sha256'];file_sha = ctx['seed']['binding']['package_file_sha256']
    return {'package_ref':ref,'package_sha256':sha,'package_file_sha256':file_sha,
        'version':len(history),'entries':entries,'complete':len(history)==ctx['manifest']['batch_count'],
        'revision_binding':deepcopy(ctx['seed']['binding']),
        'excluded_keys':sorted([list(k) for k in ctx['seed']['blocked_keys']]),'runtime_verified':False}
