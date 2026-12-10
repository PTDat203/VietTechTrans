"""Immutable per-unit checkpoints with an atomic committed head. One stage writer."""
from pathlib import Path
import os
import re
import uuid

from core9.phase01.storage import atomic_document, canonical, digest
from .workspace import file_hash, json_file, need, publish
from .code_transition import execution_identity


LONG_STAGES = ('create-a','verify-a','validation','test','benchmark-teacher','benchmark-a')


class StagePaused(Exception):
    def __init__(self, receipt):
        self.receipt = receipt
        super().__init__('Đã lưu/kiểm checkpoint; stage paused')


class StageCheckpoint:
    def __init__(self, workspace, stage, identity, *, resume=False):
        need(stage in LONG_STAGES,'Stage không hỗ trợ checkpoint')
        self.ws, self.stage = workspace, stage
        self.base = 'checkpoints/'+stage
        self.identity = identity
        session_path = self.path('session.json')
        if resume:
            need(session_path.is_file(),'Không có session để resume; không tự nhận pending cũ')
            self.session = json_file(session_path)
            need(type(self.session.get('schema_version')) is int and self.session['schema_version'] == 1
                 and self.session.get('kind') == 'phase03-stage-session' and self.session.get('stage') == stage,
                 'Session khác schema/stage')
        else:
            need(not self.path('').exists(),'Session đã tồn tại; cần resume, không ghi đè')
            self.path('').mkdir(parents=True)
            self.session = {'schema_version':1,'kind':'phase03-stage-session','stage':stage,
                            'session_id':uuid.uuid4().hex,'identity':identity}
            # Publish a valid cursor0 head before session becomes resumable.
            atomic_document(self.path('head.json'),{'schema_version':1,'session_sha256':digest(self.session),
                                                    'cursor':0,'checkpoint':None})
            publish(session_path,self.session)
        self.session_hash = digest(self.session)
        self.execution_hash = execution_identity(self.ws,stage,self.session,identity)
        self.records = []
        self.units = None
        self.read_head()
        self.acknowledged_request = None
        if self.path('state.json').exists():
            state = json_file(self.path('state.json'))
            need(state.get('session_sha256') == self.session_hash and type(state.get('cursor')) is int
                 and 0 <= state['cursor'] <= self.cursor,'State khác session/cursor')
            need(self.cursor==0 or state.get('execution_sha256',self.session_hash)==self.execution_hash,
                 'State khác phiên code thực thi')
            if state.get('kind') == 'phase03-paused':
                need(state['cursor'] == self.cursor and state['head'] == self.head,'Head khác receipt pause')
            self.acknowledged_request = state.get('acknowledged_request')

    def path(self, ref):
        return self.ws.path(self.base+('/'+ref if ref else ''))

    def pin(self, ref):
        return self.ws.pin(self.base+'/'+ref)

    def read_head(self):
        self.records = []; self.head = None
        need(self.path('head.json').is_file(),'Thiếu head; không tự reset cursor hoặc nhận orphan')
        head = json_file(self.path('head.json'))
        need(type(head.get('schema_version')) is int and head['schema_version'] == 1
             and head.get('session_sha256') == self.session_hash and type(head.get('cursor')) is int
             and head['cursor'] >= 0,'Head sai schema/session/cursor')
        if head['cursor'] == 0:
            need(head.get('checkpoint') is None,'Cursor0 không được có checkpoint')
            self.head=head
            return
        pin = head['checkpoint']; seen = set(); expected = head['cursor']
        while pin is not None:
            need(isinstance(pin,dict) and set(pin) == {'ref','sha256'}
                 and re.fullmatch(re.escape(self.base)+r'/commits/[0-9a-f]{32}/manifest.json',pin['ref'])
                 and pin['ref'] not in seen,'Checkpoint ref/cycle không hợp lệ')
            seen.add(pin['ref']); record = self.ws.pinned(pin)
            need(type(record.get('schema_version')) is int and record['schema_version'] == 1
                 and record.get('kind') == 'phase03-unit-checkpoint'
                 and record.get('session_sha256') == self.session_hash
                 and record.get('execution_sha256',self.session_hash)==self.execution_hash
                 and type(record.get('cursor')) is int and record['cursor'] == expected
                 and set(record.get('files',{})) in ({'payload.json'},{'payload.json','tensor.safetensors'}),
                 'Checkpoint sai cursor/session/files')
            folder_ref = pin['ref'].rsplit('/',1)[0]
            need({p.name for p in self.ws.path(folder_ref).iterdir()} == set(record['files'])|{'manifest.json'},
                 'Checkpoint folder có file thừa/thiếu')
            for name,meta in record['files'].items():
                path = self.ws.path(folder_ref+'/'+name)
                need(path.stat().st_size == meta['bytes'] and file_hash(path) == meta['sha256'],'Checkpoint file đổi/hỏng')
            payload = json_file(self.ws.path(folder_ref+'/payload.json'))
            self.records.append({'manifest':record,'payload':payload,'folder_ref':folder_ref})
            pin = record['previous']; expected -= 1
        need(expected == 0,'Checkpoint thiếu prefix')
        self.records.reverse(); self.head = head

    @property
    def cursor(self): return len(self.records)

    def bind_units(self, units, validator):
        need(isinstance(units,list) and units and all(isinstance(u,str) and u for u in units)
             and len(set(units)) == len(units),'Units rỗng/trùng/sai kiểu')
        payload = {'schema_version':1,'session_sha256':self.session_hash,'units':units}
        path = self.path('units.json')
        if path.exists(): need(json_file(path) == payload,'Membership/thứ tự units thay đổi')
        else:
            need(self.cursor == 0,'Thiếu units trong checkpoint có cursor')
            publish(path,payload)
        self.units, self.validator = units, validator
        need(self.cursor <= len(units),'Cursor vượt tổng units')
        for index,r in enumerate(self.records):
            need(r['manifest']['unit'] == units[index],'Unit checkpoint sai thứ tự')
            validator(index,r['payload'],self.ws.path(r['folder_ref']))

    def commit(self, payload, *, blob_writer=None):
        need(self.units is not None and self.cursor < len(self.units),'Chưa bind units hoặc đã đủ')
        cursor = self.cursor+1; ref = self.base+'/commits/'+uuid.uuid4().hex
        with self.ws.folder(ref) as folder:
            publish(folder/'payload.json',payload)
            if blob_writer is not None:
                blob_writer(folder/'tensor.safetensors')
                with (folder/'tensor.safetensors').open('r+b') as handle: os.fsync(handle.fileno())
            self.validator(cursor-1,payload,folder)
            names = ('payload.json','tensor.safetensors') if blob_writer is not None else ('payload.json',)
            files = {n:{'bytes':(folder/n).stat().st_size,'sha256':file_hash(folder/n)} for n in names}
            manifest = {'schema_version':1,'kind':'phase03-unit-checkpoint','session_sha256':self.session_hash,
                        'execution_sha256':self.execution_hash,
                        'cursor':cursor,'unit':self.units[cursor-1],
                        'previous':self.head['checkpoint'] if self.head else None,'files':files}
            publish(folder/'manifest.json',manifest)
        pin = self.ws.pin(ref+'/manifest.json')
        head = {'schema_version':1,'session_sha256':self.session_hash,'cursor':cursor,'checkpoint':pin}
        atomic_document(self.path('head.json'),head)
        need(json_file(self.path('head.json')) == head and self.ws.pinned(pin) == manifest,'Checkpoint chưa readback đúng')
        self.head = head
        self.records.append({'manifest':manifest,'payload':payload,'folder_ref':ref})

    def pause_requested(self):
        path = self.path('pause.json')
        if not path.exists():return False
        pin = json_file(path)
        request = self.ws.pinned(pin)
        need(re.fullmatch(re.escape(self.base)+r'/requests/[0-9a-f]{32}.json',pin['ref'])
             and type(request.get('schema_version')) is int and request['schema_version'] == 1
             and request.get('kind') == 'phase03-pause-request'
             and request.get('session_sha256') == self.session_hash and request.get('stage') == self.stage,
             'Pause request sai session')
        return pin != self.acknowledged_request

    def boundary(self):
        if self.pause_requested(): self.suspend('request')

    def suspend(self, reason):
        # Reload only committed head; orphan/pending commits are never adopted.
        self.read_head()
        if self.units is not None:self.bind_units(self.units,self.validator)
        pin = json_file(self.path('pause.json')) if self.path('pause.json').exists() else None
        if pin is not None:
            request = self.ws.pinned(pin)
            need(request.get('session_sha256') == self.session_hash,'Pause khác session')
        receipt = {'schema_version':1,'kind':'phase03-paused','stage':self.stage,'session_sha256':self.session_hash,
                   'execution_sha256':self.execution_hash,
                   'cursor':self.cursor,'head':self.head,'reason':reason,'acknowledged_request':pin}
        atomic_document(self.path('state.json'),receipt)
        need(json_file(self.path('state.json')) == receipt,'Chưa kiểm được receipt pause')
        raise StagePaused(receipt)

    def state(self, status):
        atomic_document(self.path('state.json'),{'schema_version':1,'session_sha256':self.session_hash,
                        'execution_sha256':self.execution_hash,
                        'status':status,'cursor':self.cursor,'acknowledged_request':self.acknowledged_request})

    def publication(self, output):
        path = self.path('publication.json')
        if not path.exists():return None
        p = json_file(path)
        need(type(p.get('schema_version')) is int and p['schema_version'] == 1
             and p['session_sha256'] == self.session_hash and p['output'] == output
             and p.get('execution_sha256',self.session_hash)==self.execution_hash
             and re.fullmatch(r'\.pending-r-[0-9a-f]{32}',p['pending']), 'Publication sai session/output/pending')
        destination = self.ws.path(output)
        folder = destination if destination.exists() else self.ws.path(p['pending'])
        need(folder.is_dir(),'Publication thiếu pending/output')
        need({f.name for f in folder.iterdir()} == set(p['files']),'Publication thiếu/thừa file')
        for name,meta in p['files'].items():
            f = self.ws.path(folder.relative_to(self.ws.root).as_posix()+'/'+name)
            need(f.is_file() and f.stat().st_size == meta['bytes'] and file_hash(f) == meta['sha256'],'Publication file đổi')
        return p

    def finish(self, output, write):
        need(self.units is not None and self.cursor == len(self.units),'Chưa đủ unit checkpoint')
        self.boundary()
        p = self.publication(output)
        if p is None:
            need(not self.ws.path(output).exists(),'Output cũ không có publication; không ghi đè')
            ref = '.pending-r-'+uuid.uuid4().hex
            folder = self.ws.path(ref);folder.mkdir()
            write(folder)
            files = {}
            for f in folder.iterdir():
                f = self.ws.path(ref+'/'+f.name)
                need(f.is_file(),'Output phải flat')
                with f.open('r+b') as handle:os.fsync(handle.fileno())
                files[f.name] = {'bytes':f.stat().st_size,'sha256':file_hash(f)}
            publish(self.path('publication.json'),{'schema_version':1,'session_sha256':self.session_hash,
                    'execution_sha256':self.execution_hash,
                    'output':output,'pending':ref,'files':files})
            p = self.publication(output)
        self.boundary()  # Verified output remains reusable if pause arrives during final assembly.
        if not self.ws.path(output).exists():os.rename(self.ws.path(p['pending']),self.ws.path(output))
        self.publication(output);self.state('completed')

    def recover_publication(self, output):
        p = self.publication(output)
        if p is None:return False
        need(self.path('units.json').is_file(),'Publication thiếu units')
        units = json_file(self.path('units.json'))
        need(units['session_sha256'] == self.session_hash and self.cursor == len(units['units']), 'Publication chưa đủ checkpoint')
        need([r['manifest']['unit'] for r in self.records] == units['units'],'Publication sai thứ tự unit')
        if not self.ws.path(output).exists():os.rename(self.ws.path(p['pending']),self.ws.path(output))
        self.publication(output);self.state('completed')
        return True


def request_pause(workspace,stage):
    need(stage in LONG_STAGES,'Stage không hỗ trợ pause')
    base='checkpoints/'+stage;session=json_file(workspace.path(base+'/session.json'))
    if workspace.path(base+'/state.json').exists():
        need(json_file(workspace.path(base+'/state.json')).get('status') != 'completed','Stage đã hoàn tất')
    ref=base+'/requests/'+uuid.uuid4().hex+'.json'
    publish(workspace.path(ref),{'schema_version':1,'kind':'phase03-pause-request','stage':stage,
                              'session_sha256':digest(session)})
    atomic_document(workspace.path(base+'/pause.json'),workspace.pin(ref))
    return {'stage':stage,'status':'pause_requested','paused':False}
