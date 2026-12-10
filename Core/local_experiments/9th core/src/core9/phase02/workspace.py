"""Workspace run teacher local, tách scope quyền khỏi vòng runner dùng chung."""

from pathlib import Path
import re

from core9.phase01.holdout_reader import _safe_path
from core9.phase01.storage import PipelineError

RELEASE_VARIANTS = ('original', 'merge-a')


class TeacherWorkspace:
    def __init__(self, project_root, run_id, *, execution_enabled=False, release_variant='original'):
        if execution_enabled is not True:
            raise PipelineError('Thực thi teacher đang đóng')
        if not isinstance(run_id,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',run_id):
            raise PipelineError('run_id không hợp lệ')
        if release_variant not in RELEASE_VARIANTS:
            raise PipelineError('Nhánh release không hợp lệ')
        self.release_variant = release_variant
        self.project_root=Path(project_root).absolute()
        self.run_id=run_id
        self.ref='jobs/phase02/'+run_id
        self.root=_safe_path(self.project_root,self.ref,prefix='jobs/phase02')
        self.checkpoint_file_limit=1024*1024*1024

    def release_ref(self, name):
        """Chỉ phase5–7; selection/checkpoint vẫn dùng chung và bất biến."""
        return 'release/' + ('merge-a/' if self.release_variant == 'merge-a' else '') + name

    @property
    def merged_validation_ref(self):
        return 'evaluation/validation/' + ('merged-a' if self.release_variant == 'merge-a' else 'merged')

    def test_ref(self, name):
        return 'evaluation/test/' + ('merge-a/' if self.release_variant == 'merge-a' else '') + name

    def path(self, value):
        value=Path(value)
        if value.is_absolute():
            try:ref=value.relative_to(self.project_root).as_posix()
            except ValueError as error:raise PipelineError('Path thoát project') from error
        else:ref=self.ref+'/'+value.as_posix()
        path=_safe_path(self.project_root,ref,prefix='jobs/phase02')
        if not path.is_relative_to(self.root):raise PipelineError('Path thoát run')
        return path
