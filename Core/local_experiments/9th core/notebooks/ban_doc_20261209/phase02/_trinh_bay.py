"""Các bảng đọc kết quả Phase 2; không thực thi train, merge hoặc model."""

from collections import Counter
from pathlib import Path
import hashlib
import html
import json

from IPython.display import HTML, Markdown, display
from core9.phase01.storage import digest
from core9.phase02.completion import checked_rows, document, pin
from core9.phase02.dataset import load_split
from core9.phase02.manual import profile
from core9.phase02.notebook_views import load_view
from core9.phase02.tokenization import translation_examples
from core9.phase02.validation import read_validation_artifact

RUN_ID = 'r4-teacher-cmd-20261204-001'
HANDOFF_SHA = 'aa2421ce5a285610b651a18c95a83cc31f7712f1291516b992459ed817afb2f0'
DIRECTIONS = [('en_to_vi', 'Anh → Việt'), ('vi_to_en', 'Việt → Anh')]
GROUPS = [('all', 'Toàn tập'), ('general', 'Đời thường'),
          ('it_communication', 'Giao tiếp IT'), ('it_technical', 'Kỹ thuật IT')]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def table(columns, rows):
    def cell(value):
        return html.escape(str(value)).replace('\n', '<br>')
    head = ''.join('<th>' + cell(x) + '</th>' for x in columns)
    body = ''.join('<tr>' + ''.join('<td>' + cell(x) + '</td>' for x in row) + '</tr>' for row in rows)
    display(HTML('<div style="overflow-x:auto"><table><thead><tr>' + head
                 + '</tr></thead><tbody>' + body + '</tbody></table></div>'))


def note(text):
    display(Markdown(text))


class Report:
    def __init__(self, root):
        self.root = Path(root)
        self.manual, self.config, self.ws = profile(self.root)
        require(self.ws.run_id == RUN_ID, 'Profile trỏ sang run khác')
        self.run = self.root / self.ws.ref
        self.selection = document(self.run / 'release/selection.json')
        self.comparison = document(self.run / 'release/merge-comparison.json')
        self.handoff = document(self.run / 'release/test-source-v2/phase03-handoff.json')
        require(hashlib.sha256((self.run / 'release/test-source-v2/phase03-handoff.json').read_bytes()).hexdigest()
                == HANDOFF_SHA, 'Handoff khác pin chính thức')
        require(self.selection['run_id'] == RUN_ID and self.selection['evidence']['config_sha256'] == digest(self.config),
                'Selection khác run/config')
        require(self.comparison['selection'] == pin(self.ws, 'release/selection.json')
                and self.comparison['artifact'] == pin(self.ws, 'release/teacher-merged/artifact.json')
                and self.comparison['release_variant'] == 'original', 'Sai nguồn merge ORIGINAL')
        self.results = {'run_id': RUN_ID, 'read_only': True}

    def checked_view(self, stage):
        value = load_view(self.root, stage, release_variant='original')
        require(not any(result is False for _, result, _ in value['checks']), 'Bảng kiểm có lỗi')
        return value

    def training(self):
        self.checked_view('train')
        self.checked_view('selection')
        cfg = self.config
        state = json.loads((self.run / 'status.json').read_text(encoding='utf-8'))
        require(state['binding']['run_id'] == RUN_ID and state['mode'] == 'teacher_lora', 'Sai trạng thái train')
        table(['Chuẩn bị', 'Giá trị đã dùng'], [
            ['Model nền', cfg['model']['id']],
            ['Phần được học', 'Chỉ LoRA; trọng số EnViT5 gốc giữ cố định khi train'],
            ['Vị trí gắn LoRA', ', '.join(cfg['lora']['target_modules']) + ' trong attention'],
            ['Độ lớn phần điều chỉnh', f"r={cfg['lora']['r']}; alpha={cfg['lora']['alpha']}"],
            ['Số adapter', cfg['model']['adapter_count']],
            ['Dữ liệu train', cfg['dataset']['manifest_ref']],
            ['Learning rate ban đầu', cfg['training']['learning_rate']],
            ['Số lượt qua tập train (epoch)', cfg['training']['max_epochs']],
            ['Mẫu mỗi lượt nhỏ / số lượt tích lũy', f"{cfg['training']['micro_batch_size']} / {cfg['training']['gradient_accumulation_steps']}"],
            ['Cấu hình thực thi có pin', self.manual['config']['ref']],
        ])
        note('**Kết quả train đã lưu** — đây là lần huấn luyện trước đây, không phải notebook đang train.')
        table(['Kết quả', 'Giá trị'], [
            ['Trạng thái', state['status']], ['Đã train teacher', 'Có' if state['teacher_trained'] else 'Chưa'],
            ['Update thực tế / kế hoạch', f"{state['optimizer_step']:,} / {state['planned_updates']:,}"],
            ['Lượt mẫu nhỏ đã xử lý', f"{state['micro_batches']:,}"],
            ['Loss lần ghi cuối', f"{state['loss']:.6f}"], ['Loss trung bình đã ghi', f"{state['mean_loss']:.6f}"],
            ['Checkpoint được chọn', self.selection['evidence']['checkpoint']['ref']],
        ])
        counts = Counter(item['verdict'] for item in self.selection['review']['items'])
        table(['Chọn checkpoint trước merge', 'Kết quả'], [
            ['Quyết định', self.selection['review']['decision']],
            ['Review validation đã lưu', f"{sum(counts.values())} mẫu; {counts['acceptable']} chấp nhận / {counts['problem']} có vấn đề"],
            ['Hồ sơ', self.ws.ref + '/release/selection.json'],
        ])
        note('Loss đo sai lệch trên dữ liệu dùng để học; loss thấp không tự chứng minh chất lượng validation/test tốt hơn. '
             'Sau bước này thu được **EnViT5 gốc + adapter LoRA đã học**. Checkpoint được chọn trước khi merge; '
             'các lỗi review đã lưu vẫn được giữ nguyên.')
        self.results.update(stage=2, updates=state['optimizer_step'], training_completed=state['teacher_trained'], review_counts=dict(counts))

    def merging(self):
        self.checked_view('merge')
        manifest = document(self.run / 'release/teacher-merged/artifact.json')
        outputs = self.comparison['summary']['outputs']
        table(['Đầu vào / thao tác / đầu ra', 'Nội dung'], [
            ['Đầu vào 1', 'EnViT5 nền đúng phiên đã pin'],
            ['Đầu vào 2', 'Adapter LoRA của checkpoint ' + self.selection['evidence']['checkpoint']['ref']],
            ['Merge', 'Gộp phần điều chỉnh LoRA đã học vào trọng số của bản EnViT5 xuất ra'],
            ['Đầu ra được chọn', 'Teacher merged ORIGINAL'],
            ['Thư mục model đầy đủ', self.ws.ref + '/release/teacher-merged/'],
            ['Cách nạp', 'Dùng snapshot ORIGINAL cùng tokenizer; không cần nạp adapter rời'],
        ])
        table(['Kiểm trước/sau merge trên validation', 'Kết quả'], [
            ['Đầu ra được đối chiếu', outputs['count']],
            ['Văn bản có khác biệt', outputs['different_text_count']],
            ['Tỷ lệ khác (%)', outputs['different_text_percent']],
        ])
        metrics = self.comparison['summary']['metrics']
        rows = []
        for direction, label in DIRECTIONS:
            before, after = metrics['before'][direction]['all'], metrics['after'][direction]['all']
            rows.append([label, f"{before['chrf++']:.2f}", f"{after['chrf++']:.2f}",
                         f"{before['bleu']:.2f}", f"{after['bleu']:.2f}"])
        table(['Hướng', 'chrF++ LoRA rời', 'chrF++ đã merge', 'BLEU LoRA rời', 'BLEU đã merge'], rows)
        table(['File trong snapshot ORIGINAL', 'Dung lượng byte'], [[name, item['bytes']] for name, item in manifest['files'].items()])
        note('Đây là đối chiếu **cùng model đã fine-tune, trước và sau merge**. So sánh với model gốc trước train nằm ở notebook 04 và 05. '
             'Merge không huấn luyện thêm. Cờ `accepted=false` của tiêu chí exact cũ được giữ trong hồ sơ lịch sử; '
             'quyết định hiện hành chấp nhận ORIGINAL cùng báo cáo khác biệt đã nêu.')
        self.results.update(stage=3, different_outputs=outputs['different_text_count'], total_outputs=outputs['count'])

    def evaluation(self, split):
        require(split in ('validation', 'test'), 'Sai tập đánh giá')
        reports, predictions = {}, {}
        if split == 'validation':
            examples = translation_examples(load_split(self.root, self.config, split='validation', usage='validation')['records'])
            records = [('baseline', self.selection['evidence']['baseline'], 'pretrained'),
                       ('merged', self.comparison['merged_validation'], self.comparison['artifact'])]
            for model, record, checkpoint in records:
                ref = f'evaluation/validation/{model}/report.json'
                require(record == pin(self.ws, ref), 'Sai ref/hash report validation')
                report, rows, sha = checked_rows(self.ws, ref, self.config, examples, checkpoint)
                require(sha == record['sha256'], 'Report validation đổi hash')
                reports[model], predictions[model] = report, rows
        else:
            view = self.checked_view('test')
            self.results['verification_scope'] = view['verification_scope']
            summary = document(self.run / 'release/test-source-v2/test-summary.json')
            for model in ('baseline', 'merged'):
                ref = f'evaluation/test/source-v2/{model}/report.json'
                require(summary['reports'][model] == pin(self.ws, ref), 'Sai ref/hash report test')
                reports[model], _ = read_validation_artifact((self.run / ref).parent, expected_kind='phase02-test',
                    expected_report_sha256=summary['reports'][model]['sha256'])
                predictions[model] = [json.loads(line) for line in (self.run / ref).with_name('predictions.jsonl').read_text(encoding='utf-8').splitlines()]
        before, after = predictions['baseline'], predictions['merged']
        require(len(before) == len(after) == 8000, 'Thiếu đầu ra')
        identity = ('sample_id', 'pair_id', 'group', 'direction', 'reference')
        require(all(all(a[k] == b[k] for k in identity) for a, b in zip(before, after)), 'Khác mẫu/hướng/nhóm/reference trước sau')
        scores = []
        for metric in ('chrf++', 'bleu'):
            rows = []
            for direction, label in DIRECTIONS:
                for group, group_label in GROUPS:
                    a, b = reports['baseline']['metrics'][direction][group], reports['merged']['metrics'][direction][group]
                    require(a['count'] == b['count'], 'Số mẫu khác nhau')
                    rows.append([label, group_label, a['count'], f'{a[metric]:.2f}', f'{b[metric]:.2f}', f'{b[metric]-a[metric]:+.2f}'])
                    scores.append({'direction': direction, 'group': group, 'metric': metric,
                                   'before': a[metric], 'after': b[metric], 'delta': b[metric]-a[metric], 'count': a['count']})
            note('**' + ('chrF++' if metric == 'chrf++' else 'BLEU') + '** — Δ = teacher merged − model gốc, đơn vị điểm.')
            table(['Hướng', 'Nhóm', 'Mẫu/model', 'EnViT5 gốc', 'Teacher đã merge', 'Δ điểm'], rows)
        table(['Model', 'Đầu ra', 'Chạm trần sinh', 'Thiếu dấu kết thúc EOS'], [
            [label, reports[model]['count'], reports[model]['generation_statistics']['cap_hits'], reports[model]['generation_statistics']['without_eos']]
            for model, label in [('baseline', 'EnViT5 gốc'), ('merged', 'Teacher merged ORIGINAL')]])
        note('Điểm tổng giảm ở cả hai hướng; các nhóm có thể tăng/giảm riêng như bảng. '
             'chrF++/BLEU đo mức gần bản tham chiếu, không bảo đảm đúng nghĩa mọi câu. '
             'Mỗi tập có 4.000 cặp và 8.000 đầu ra/model khi dịch hai hướng.')
        self.results.update(stage=4 if split == 'validation' else 5, split=split, scores=scores, outputs_per_model=len(before))
        if split == 'validation':
            self.examples(examples, predictions)
        else:
            note('**Phạm vi test:** cùng tập đã khóa, cùng quy trình sinh đã pin; kiểm ID theo audit và tính lại điểm từ prediction/reference đã lưu. '
                 'View chưa tự đối chiếu reference test với corpus gốc. Không dùng test để chọn lại hoặc điều chỉnh teacher. '
                 'Ví dụ minh họa ở notebook 04 lấy từ validation; notebook này không mở thêm câu test.')

    def examples(self, examples, predictions):
        specifications = [
            ('3643b511222c2636abe0b6bb86a40dbce59250c30a50269af07ebfbc8e81eaf9/vi_to_en', 'Tốt hơn: sửa ngữ pháp số nhiều.'),
            ('6e578b894839b2c0b89c4affed12cf59a2d9d2146b9a4fde7ac0ed54a7805474/en_to_vi', 'Kém hơn: tự thêm nghĩa địa điểm vào “this”.'),
            ('real9-gnu-coreutils-8-30-vi-s01-301/en_to_vi', 'Tốt hơn: giữ đúng ký hiệu thay thế %s.'),
            ('real9-gnu-wget-1-25-0-vi-s01-583/en_to_vi', 'Kém hơn: “thiếu cột” thành “bỏ cột”, đổi nghĩa thông báo lỗi.'),
        ]
        source = {row['sample_id']: row for row in examples}
        before = {row['sample_id']: row for row in predictions['baseline']}
        after = {row['sample_id']: row for row in predictions['merged']}
        note('### Ví dụ validation\nCác ví dụ minh họa đã dùng trong review; không đại diện tỷ lệ tốt/xấu của toàn tập.')
        rows_for_proof = []
        review_path = self.root / self.config['evaluation']['review_ids_ref']
        require(hashlib.sha256(review_path.read_bytes()).hexdigest() == self.config['evaluation']['review_ids_sha256'], 'Danh sách review đổi hash')
        review_ids = set(json.loads(review_path.read_text(encoding='utf-8'))['sample_ids'])
        for sid, comment in specifications:
            require(sid in review_ids and before[sid]['reference'] == after[sid]['reference'], 'Ví dụ khác nguồn review/reference')
            text = source[sid]['source']
            if text.startswith(('en: ', 'vi: ')):
                text = text[4:]
            table(['Phần đối chiếu', 'Nội dung'], [['Câu nguồn', text], ['Bản tham chiếu', after[sid]['reference']],
                ['EnViT5 gốc', before[sid]['prediction']], ['Teacher merged ORIGINAL', after[sid]['prediction']], ['Nhận xét', comment], ['Mã mẫu', sid]])
            rows_for_proof.append({'sample_id': sid, 'baseline': before[sid]['prediction'], 'merged': after[sid]['prediction']})
        self.results['examples'] = rows_for_proof

    def delivery(self):
        view = self.checked_view('handoff')
        item = self.handoff
        manifest = document(self.run / 'release/teacher-merged/artifact.json')
        table(['Bàn giao gì?', 'Đường dẫn / ý nghĩa'], [
            ['Model dùng cho Phase 3', self.ws.ref + '/' + item['model_ref'] + '/'],
            ['Dạng model', 'EnViT5 đã fine-tune LoRA và merge thành snapshot đầy đủ'],
            ['Manifest model', self.ws.ref + '/' + item['model_manifest']['ref']],
            ['Handoff chính thức', self.ws.ref + '/release/test-source-v2/phase03-handoff.json'],
            ['Phiên bàn giao / test', f"schema {item['schema_version']} / {item['test_protocol']}"],
            ['Mã kiểm tra file handoff', HANDOFF_SHA],
            ['Mục đích nhận', 'Nguồn teacher cho việc giảm block và kế thừa trọng số ở Phase 3'],
            ['Vai trò glossary', 'Tài nguyên tra cứu riêng trên câu sau dịch; không train vào teacher'],
        ])
        table(['File cần mang cùng snapshot', 'Vai trò'], [[name,
            'Trọng số model đầy đủ' if name == 'model.safetensors' else 'Cấu hình hoặc tokenizer của đúng snapshot']
            for name in manifest['files']])
        refs = [('selection', 'Quyết định chọn checkpoint'), ('merge_comparison', 'Đối chiếu trước/sau merge'),
                ('freeze', 'Khóa teacher trước test'), ('test_freeze', 'Khóa quy trình test source-v2'),
                ('test_summary', 'Kết quả test của model gốc và teacher')]
        table(['Hồ sơ kèm theo', 'Ref tính từ thư mục run', 'SHA256'], [[label, item[key]['ref'], item[key]['sha256']] for key, label in refs])
        note('**Kết luận bàn giao:** Phase 2 đã hoàn tất thực thi và bàn giao teacher ORIGINAL. '
             'Teacher có điểm tổng thấp hơn model gốc; quyết định chọn không chứng minh chất lượng tốt hơn. '
             'Chỉ chép file handoff JSON sẽ thiếu weights, tokenizer và các hồ sơ mà nó tham chiếu. '
             'Checkpoint LoRA/phục hồi được giữ riêng; snapshot merged dùng để nhận và chạy teacher. '
             'Các cờ nguồn về chưa kiểm student phản ánh thời điểm bàn giao Phase 2; kết quả A10/10 về sau nằm trong hồ sơ Phase 3.')
        note('Bàn giao ở đây là bàn giao nghiên cứu trong cây project local. Không đồng nghĩa các weights/hồ sơ đã được đưa lên GitHub hoặc App Product đã tiếp nhận.')
        self.results.update(stage=6, handoff_sha256=HANDOFF_SHA, snapshot_files=list(manifest['files']), verification_scope=view['verification_scope'])


def show(root, stage):
    report = Report(root)
    {2: report.training, 3: report.merging, 4: lambda: report.evaluation('validation'),
     5: lambda: report.evaluation('test'), 6: report.delivery}[stage]()
    note('### Tổng kết\nCác bảng trên được đọc và kiểm từ kết quả đã lưu. Notebook này không train LoRA, merge lại, nạp model hoặc sinh bản dịch mới.')
    return report.results
