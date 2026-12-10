"""Bảng trình bày Phase 3 từ kết quả đã lưu; không tạo hoặc chạy model."""
from collections import Counter
from pathlib import Path
import html
import json
import unicodedata

from IPython.display import HTML, Markdown, display
from core9.phase01.storage import digest
from core9.phase02.validation import corpus_metrics, generation_statistics, read_validation_artifact
from core9.phase03.evaluation import protocol, read_examples, read_predictions
from core9.phase03.handoff import verify_handoff
from core9.phase03.notebook_views import view
from core9.phase03.resources import validate_measurement_summary
from core9.phase03.workspace import Phase3Workspace, file_hash, json_file

RUN_ID = 'a10-10-20261207-001'
HANDOFF_SHA = '88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2'
DIRECTIONS = [('en_to_vi', 'Anh → Việt'), ('vi_to_en', 'Việt → Anh')]
GROUPS = [('all', 'Toàn tập'), ('general', 'Đời thường'),
          ('it_communication', 'Giao tiếp IT'), ('it_technical', 'Kỹ thuật IT')]


def require(value, message):
    if not value:
        raise ValueError(message)


def note(text):
    display(Markdown(text))


def table(columns, rows):
    def cell(value):
        return html.escape(str(value)).replace('\n', '<br>')
    head = ''.join('<th>' + cell(x) + '</th>' for x in columns)
    body = ''.join('<tr>' + ''.join('<td>' + cell(x) + '</td>' for x in row) + '</tr>' for row in rows)
    display(HTML('<div style="overflow-x:auto"><table><thead><tr>' + head
                 + '</tr></thead><tbody>' + body + '</tbody></table></div>'))


class Report:
    def __init__(self, root):
        self.root = Path(root)
        self.config = json_file(self.root / 'configs/phase03/candidate-a.json', checked=False)
        require(self.config['run_id'] == RUN_ID, 'Sai run Phase 3')
        self.ws = Phase3Workspace(self.root, RUN_ID)
        self.run = self.ws.root
        require(not self.ws.path('.writer').exists(), 'Còn tiến trình ghi kết quả')
        require(file_hash(self.ws.path('handoff/phase04-handoff.json')) == HANDOFF_SHA, 'Handoff khác pin chính thức')
        self.handoff = json_file(self.ws.path('handoff/phase04-handoff.json'))
        self.freeze = self.ws.pinned(self.handoff['freeze'])
        require(self.freeze['config'] == self.config, 'Freeze khác cấu hình')
        require(digest(self.freeze['code_files']) == self.freeze['binding']['code_sha256'], 'Sai liên kết code lịch sử')
        self.manifest = json_file(self.ws.path('candidate/manifest.json'))
        require(self.manifest['mapping'] == self.config['mapping'] and self.manifest['source_handoff'] == self.config['teacher_handoff'], 'Sai mapping/nguồn')
        require(self.manifest['candidate'] == 'A-10-10' and self.manifest['synthetic'] is False, 'Sai model hoặc dùng fixture')
        self.results = {'run_id': RUN_ID, 'read_only': True, 'new_model_execution': False,
                        'test_corpus_opened': False, 'historical_source_bytes_verified': False}
        self._teacher = None

    def teacher(self):
        if self._teacher is None:
            self._teacher = verify_handoff(self.root, self.config['teacher_handoff'])
        return self._teacher

    def section(self, name):
        result = view(self.root, name)
        require(not any(item.get('status') == 'NOT_RUN' for item in result['reports'].values()), 'Thiếu báo cáo của mốc ' + name)
        return result['reports']

    def pinned(self, name):
        record = self.freeze['evidence'][name]
        require(self.ws.pin(record['ref']) == record, 'Bằng chứng đổi hash: ' + name)
        return json_file(self.ws.path(record['ref']), checked=name != 'review')

    def overview(self):
        self.section('overview')
        teacher = self.pinned('teacher_resources')
        student = self.pinned('student_resources')
        table(['Mục tiêu', 'Cách thực hiện / kết quả'], [
            ['Đầu vào', 'Teacher EnViT5 ORIGINAL đã fine-tune LoRA và merge ở Phase 2'],
            ['Thu nhỏ', 'Teacher 12 encoder / 12 decoder → A10 encoder / 10 decoder'],
            ['Cách tạo A', 'Bỏ bớt block, chép trọng số của block được giữ; không train lại hoặc dùng nhãn dịch teacher'],
            ['Số tham số duy nhất', f"{teacher['unique_parameters']:,} → {student['unique_parameters']:,}"],
            ['Dung lượng weights (MiB)', f"{teacher['weights_file_bytes']/2**20:.2f} → {student['weights_file_bytes']/2**20:.2f}"],
            ['Kết quả chất lượng', 'Đã validation/test; điểm tổng thấp hơn teacher ở cả hai hướng'],
            ['Tra thuật ngữ', 'Đọc câu B sau dịch, tìm đoạn khớp glossary; giữ nguyên B'],
            ['Bàn giao', 'Đã bàn giao local A10/10 cùng hồ sơ và giới hạn; portable=false'],
        ])
        table(['Notebook', 'Việc đã làm và nơi xem kết quả'], [
            ['01', 'Nắm mục tiêu, cấu trúc và kết quả tổng quan'], ['02', 'Kiểm đúng nguồn teacher, model/config/tokenizer'],
            ['03', 'Xem mapping block, snapshot A và kiểm kế thừa'], ['04', 'So sánh validation teacher–A, từng nhóm/hướng và ví dụ'],
            ['05', 'So sánh tài nguyên và xem glossary thực sự trả gì'], ['06', 'So sánh test và đọc bộ bàn giao, hạn chế còn giữ'],
        ])
        note('A10/10 là model giảm block của Phase 3, khác nhánh Merge A của Phase 2. '
             'Chép đúng trọng số, chất lượng dịch và nghĩa glossary là ba nội dung kiểm riêng. '
             'A được chọn cùng hạn chế, chưa có căn cứ gọi là tốt nhất trong các phương án A/B/C/D.')
        self.results.update(stage=1, teacher_parameters=teacher['unique_parameters'], student_parameters=student['unique_parameters'])

    def source(self):
        h = self.teacher()
        self.section('source')
        table(['Nguồn nhận từ Phase 2', 'Thông tin đã kiểm'], [
            ['Teacher', 'EnViT5 merged ORIGINAL, model đầy đủ'],
            ['Handoff nguồn', self.config['teacher_handoff']['ref']],
            ['SHA256 handoff nguồn', self.config['teacher_handoff']['sha256']],
            ['Model/tokenizer', h['model_folder'].relative_to(self.root).as_posix()],
            ['Cấu trúc teacher', f"{h['model_config']['num_layers']} encoder / {h['model_config']['num_decoder_layers']} decoder"],
            ['Cấu trúc sẽ tạo', '10 encoder / 10 decoder'],
            ['Tập đánh giá', 'Giữ validation/test và quy trình đánh giá đã khóa của Phase 2'],
            ['File nguồn đã kiểm hash', len(h['audited_files'])],
        ])
        table(['Đầu vào khác', 'Cách dùng trong Phase 3'], [
            ['Token hóa và quy trình sinh', 'Kế thừa đúng tokenizer, prefix, giới hạn và cờ decoding đã pin'],
            ['Glossary', 'Nguồn được chốt riêng để tra trên B; không đưa vào phép chép weights hoặc sinh câu'],
            ['Test đã mở ở Phase 2', 'Giữ lịch sử này; không gọi test Phase 3 là tập mới chưa từng dùng'],
        ])
        note('Các kiểm trên đọc file và mã kiểm tra nội dung; không nạp teacher vào bộ nhớ để dịch. '
             'Cờ chưa kiểm student trong handoff Phase 2 thuộc thời điểm bàn giao nguồn; kết quả A về sau nằm ở báo cáo Phase 3.')
        self.results.update(stage=2, source_sha256=self.config['teacher_handoff']['sha256'], audited_source_files=len(h['audited_files']))

    def candidate(self):
        h = self.teacher()
        reports = self.section('candidate')
        verification = self.pinned('verification')
        require(verification == reports['verification/report.json'], 'Báo cáo kiểm chép khác freeze')
        require(verification['copy_verification']['technical_verified'] is True, 'Chép trọng số chưa được kiểm đạt')
        for name, expected in self.manifest['files'].items():
            p = self.ws.path('candidate/' + name)
            require(p.stat().st_size == expected['bytes'] and file_hash(p) == expected['sha256'], 'Snapshot A đổi: ' + name)
            if name not in ('config.json', 'model.safetensors'):
                require(expected == h['artifact']['files'][name], 'Tokenizer hoặc generation config khác teacher')
        mapping_rows = [[target, self.config['mapping']['encoder'][target], self.config['mapping']['decoder'][target]] for target in range(10)]
        table(['Block đích của A (đếm từ 0)', 'Lấy từ encoder teacher', 'Lấy từ decoder teacher'], mapping_rows)
        table(['Thao tác', 'Kết quả / giới hạn'], [
            ['Bỏ block', 'Bỏ index 3 và 8 ở mỗi phía; giữ nguyên thứ tự các block còn lại'],
            ['Trọng số khác', 'Giữ shared embedding và lm_head riêng; giữ dtype F16/F32 từng tensor'],
            ['Snapshot A', self.handoff['model_ref']],
            ['Inventory tensor trong snapshot', len(self.manifest['tensors'])],
            ['Kiểm kế thừa đã lưu', 'technical_verified=true trong verification/report.json'],
            ['Lượt đọc này kiểm gì?', 'Mapping, refs/hash và file snapshot; không giải mã tensor để chạy lại phép chép'],
        ])
        table(['File snapshot A', 'Byte'], [[name, item['bytes']] for name, item in self.manifest['files'].items()])
        note('Index bắt đầu từ 0: block nguồn 0…11 tương ứng 12 block. A có 10 block mỗi phía. '
             'Các cờ quality_evaluated/resources_benchmarked=false trong manifest snapshot phản ánh lúc vừa tạo A; '
             'đánh giá và đo tài nguyên được lưu ở các báo cáo sau đó. Không sửa cờ hoặc pin cũ để đổi lịch sử.')
        self.results.update(stage=3, mapping=self.config['mapping'], snapshot_files=list(self.manifest['files']), technical_copy_verified=True)

    def scores(self, split, show_examples=False):
        h = self.teacher()
        reports = self.section('validation' if split == 'validation' else 'release')
        student = reports[split + '/report.json']
        comparison = reports[split + '/comparison.json']
        require(student['protocol'] == protocol(h, split), 'Quy trình đánh giá A khác nguồn')
        expected_examples = h['validation_report']['identity']['examples_sha256'] if split == 'validation' else h['test_freeze']['examples_sha256']
        require(student['examples_sha256'] == expected_examples and student['count'] == 8000, 'Sai tập/số mẫu')
        if split == 'validation':
            require(self.ws.pin('validation/report.json') == self.freeze['evidence']['validation'], 'Validation khác pin freeze')
            examples = read_examples(self.root, h, 'validation')
            a_rows = read_predictions(self.ws.path('validation'), student, examples=examples)
            teacher_ref = h['handoff']['merge_comparison']['ref']
            merged_comparison = json_file(self.root / h['run_ref'] / teacher_ref)
            teacher_pin = merged_comparison['merged_validation']
            teacher_folder = self.root / h['run_ref'] / Path(teacher_pin['ref']).parent
            expected_teacher = h['validation_report']
        else:
            require(student['freeze'] == self.handoff['freeze'] and self.ws.pin('test/report.json') == self.handoff['test'], 'Test khác freeze/handoff')
            a_rows = read_predictions(self.ws.path('test'), student)
            cfg = student['protocol']['metric_config']
            require(student['metrics'] == corpus_metrics(a_rows, cfg), 'Điểm test A khác predictions')
            require(student['generation_statistics'] == generation_statistics(a_rows, cfg['cap_hit_policy']), 'Thống kê test A khác predictions')
            teacher_summary = json_file(self.root / h['run_ref'] / h['handoff']['test_summary']['ref'])
            teacher_pin = teacher_summary['reports']['merged']
            teacher_folder = self.root / h['run_ref'] / Path(teacher_pin['ref']).parent
            expected_teacher = h['test_reports']['merged']
        teacher, _ = read_validation_artifact(teacher_folder, expected_report_sha256=teacher_pin['sha256'], expected_kind='phase02-' + split)
        require(teacher == expected_teacher, 'Teacher report khác nguồn bàn giao')
        t_rows = [json.loads(line) for line in (teacher_folder / 'predictions.jsonl').read_text(encoding='utf-8').splitlines()]
        cfg = student['protocol']['metric_config']
        require(teacher['metrics'] == corpus_metrics(t_rows, cfg), 'Điểm teacher khác predictions')
        identity = ('sample_id', 'pair_id', 'direction', 'group', 'reference')
        require(len(t_rows) == len(a_rows) == 8000 and all(all(t[k] == a[k] for k in identity) for t, a in zip(t_rows, a_rows)), 'Mẫu/reference teacher–A khác nhau')
        require(comparison['student'] == student['metrics'] and comparison['teacher'] == teacher['metrics']
                and comparison['teacher_source'] == h['handoff_pin'] and comparison['exact_output_gate'] is False, 'Comparison sai nguồn/điểm')
        scores = []
        for metric in ('chrf++', 'bleu'):
            rows = []
            for direction, label in DIRECTIONS:
                for group, group_label in GROUPS:
                    before, after = teacher['metrics'][direction][group], student['metrics'][direction][group]
                    delta = after[metric] - before[metric]
                    require(before['count'] == after['count'] and comparison['delta_student_minus_teacher'][direction][group][metric] == delta, 'Delta/số mẫu sai')
                    rows.append([label, group_label, before['count'], f'{before[metric]:.2f}', f'{after[metric]:.2f}', f'{delta:+.2f}'])
                    scores.append({'split': split, 'direction': direction, 'group': group, 'metric': metric,
                                   'teacher': before[metric], 'A': after[metric], 'delta': delta, 'count': before['count']})
            note('**' + ('chrF++' if metric == 'chrf++' else 'BLEU') + '** — Δ = A10/10 − teacher ORIGINAL, đơn vị điểm.')
            table(['Hướng', 'Nhóm', 'Mẫu/model', 'Teacher 12/12', 'A10/10', 'Δ điểm'], rows)
        table(['Model', 'Đầu ra', 'Chạm trần sinh', 'Thiếu EOS'], [[name, report['count'], report['generation_statistics']['cap_hits'], report['generation_statistics']['without_eos']]
              for name, report in [('Teacher', teacher), ('A10/10', student)]])
        note('Điểm tổng A giảm so teacher ở cả hai hướng. Mỗi tập gồm 4.000 cặp, tạo 8.000 đầu ra/model khi dịch hai hướng. '
             'Các mẫu chạm trần/thiếu EOS vẫn giữ và tính điểm; không thêm EOS, bỏ mẫu hoặc sửa bản dịch.')
        self.results.update(scores=scores, split=split, counts={'teacher': len(t_rows), 'A': len(a_rows)},
                            metrics_recomputed_from_saved_predictions=True, same_ids_and_references_verified=True,
                            reference_checked_against_locked_corpus=split == 'validation')
        if show_examples:
            self.examples(t_rows, a_rows)

    def examples(self, teacher, student):
        selected = self.pinned('review')
        ratings = {item['sample_id']: item for item in selected['items']}
        before, after = [{row['sample_id']: row for row in rows} for rows in (teacher, student)]
        ids = ['56eab530316311e10f02c5e921a03e843b1e0c862a29fb1a00387780a54543a9/en_to_vi',
               'real9-gnu-coreutils-8-30-vi-s01-301/en_to_vi', 'real9-gnu-coreutils-8-30-vi-s01-301/vi_to_en',
               'real9-gnu-wget-1-25-0-vi-s01-583/en_to_vi']
        saved = []
        note('### Ví dụ validation\nNhận xét dưới đây lấy từ review đã lưu do trợ lý đối chiếu theo ủy quyền; không phải đánh giá người độc lập hoặc đại diện toàn tập.')
        for sid in ids:
            t, a, rating = before[sid], after[sid], ratings[sid]
            source = a['source'][4:] if a['source'].startswith(('en: ', 'vi: ')) else a['source']
            table(['Nội dung', 'Bản dịch / nhận xét'], [['Nguồn', source], ['Tham chiếu', a['reference']],
                ['Teacher ORIGINAL', t['prediction']], ['A10/10', a['prediction']],
                ['Đánh giá đã lưu', rating['rating']], ['Nhận xét đã lưu', rating['note']], ['Mã mẫu', sid]])
            saved.append({'sample_id': sid, 'teacher': t['prediction'], 'A': a['prediction'], 'rating': rating['rating']})
        self.results['translation_examples'] = saved

    def validation(self):
        self.scores('validation', show_examples=True)
        selected = self.pinned('review')
        counts = Counter(x['rating'] for x in selected['items'])
        table(['Quyết định trên validation', 'Kết quả'], [['Review', f"{counts['acceptable']} chấp nhận / {counts['problem']} có vấn đề"],
              ['Lựa chọn đã ghi', selected['decision']], ['Ý nghĩa', 'Chấp nhận tổng thể cùng hạn chế; không biến mẫu có vấn đề thành đạt']])
        self.results.update(stage=4, review_counts=dict(counts))

    def resources_lookup(self):
        self.section('resources_lookup')
        teacher, student = self.pinned('teacher_resources'), self.pinned('student_resources')
        require(teacher['sample_ids'] == student['sample_ids'] and len(teacher['sample_ids']) == 60
                and teacher['method'] == student['method'] == self.config['benchmark']
                and teacher['hardware'] == student['hardware'] and teacher['protocol'] == student['protocol'], 'Benchmark khác điều kiện đo')
        for report in (teacher, student):
            validate_measurement_summary(report)
            expected = [(repeat, sid) for repeat in range(report['method']['repeats']) for sid in report['sample_ids']]
            require([(row['repeat'], row['sample_id']) for row in report['measurement']['measurements']] == expected, 'Thiếu/lặp mẫu benchmark')
        specs = [('Tham số duy nhất', 'unique_parameters', 1), ('File weights (MiB)', 'weights_file_bytes', 2**20),
                 ('RAM process lấy mẫu (GiB)', 'ram_peak_sampled_bytes', 2**30), ('CUDA allocated cao nhất (MiB)', 'cuda_peak_allocated_bytes', 2**20),
                 ('CUDA reserved cao nhất (MiB)', 'cuda_peak_reserved_bytes', 2**20), ('Thời gian nạp có kiểm tra (giây)', 'load_seconds', 1),
                 ('Độ trễ trung vị (giây)', 'median_seconds', 1), ('Độ trễ P95 (giây)', 'p95_seconds', 1),
                 ('Token sinh/giây', 'generated_tokens_per_second', 1)]
        resource_rows, proof_rows = [], []
        for label, key, scale in specs:
            a = teacher[key] if key in teacher else teacher['measurement'][key]
            b = student[key] if key in student else student['measurement'][key]
            resource_rows.append([label, f'{a/scale:,.3f}', f'{b/scale:,.3f}', f'{(b-a)/scale:+,.3f}'])
            proof_rows.append({'key': key, 'teacher': a, 'A': b, 'delta': b-a, 'scale': scale})
        table(['Đại lượng', 'Teacher', 'A10/10', 'A − teacher'], resource_rows)
        table(['Điều kiện phép đo đã lưu', 'Giá trị'], [['GPU', teacher['hardware']['gpu']], ['Mẫu/lượt', len(teacher['sample_ids'])],
              ['Lượt đo / lượt làm nóng', f"{teacher['method']['repeats']} / {teacher['method']['warmup']}"], ['Batch', teacher['protocol']['batch_size']],
              ['Phạm vi đo', 'Tokenize + chuyển dữ liệu + generate + decode; có đồng bộ CUDA; không gồm load/glossary'],
              ['RAM', 'RSS lấy mẫu mỗi 10 ms; có thể bỏ lỡ peak'], ['Thời gian load', 'A gồm kiểm inventory; không phải phép đo tốc độ đọc ổ đĩa thuần']])
        note('Đây là số đo trên máy và quy trình đã lưu, không phải phép đo mới. Độ dài output có thể khác; '
             'không suy giảm tham số thành cùng tỷ lệ giảm RAM/VRAM hoặc bảo đảm nhanh hơn trên mọi thiết bị. CUDA allocator không phải tổng VRAM toàn máy.')
        lookup = self.pinned('lookup')
        require(file_hash(self.ws.path('lookup/package.json')) == lookup['package_file_sha256']
                and file_hash(self.ws.path('lookup/matches.jsonl')) == lookup['matches_sha256'], 'Glossary/matches đổi hash')
        package = self.pinned('glossary')
        matches = [json.loads(line) for line in self.ws.path('lookup/matches.jsonl').read_text(encoding='utf-8').splitlines()]
        report = self.pinned('validation')
        predictions = read_predictions(self.ws.path('validation'), report)
        by_id = {row['sample_id']: row for row in predictions}
        require(len(matches) == lookup['count'] == 60 and [row['sample_id'] for row in matches] == teacher['sample_ids'], 'Sai mẫu lookup')
        for row in matches:
            require(row['text'] == by_id[row['sample_id']]['prediction'], 'Lookup không dùng nguyên câu B của A')
            for match in row['matches']:
                require(0 <= match['start'] < match['end'] <= len(row['text']), 'Vị trí khớp vượt câu')
                require(unicodedata.normalize('NFC', row['text'][match['start']:match['end']]).casefold()
                        == unicodedata.normalize('NFC', match['entry']['term']).casefold(), 'Vị trí khớp khác thuật ngữ')
        table(['Tra glossary sau dịch', 'Kết quả'], [['Gói', f"v{package['version']}, {len(package['entries']):,} mục"],
              ['Câu B đã tra', lookup['count']], ['Giữ nguyên B', 'Có' if lookup['text_B_unchanged'] else 'Không'],
              ['Gói hoàn tất / duyệt nghĩa toàn bộ', 'Chưa / chưa'], ['Phân nghĩa theo ngữ cảnh', 'Chưa có']])
        note('### Ví dụ glossary thực sự trả về\nCâu B hiển thị nguyên văn; đoạn khớp và vị trí được ghi trong bảng tra, không thay đổi câu B hoặc package.')
        notes = [('phân vùng', 'Ví dụ tra thuật ngữ phân vùng; cần đọc cả định nghĩa để kiểm nghĩa.'),
                 ('resolution', 'Name resolution là phân giải tên; định nghĩa ảnh số trả về ở đây không phù hợp ngữ cảnh.'),
                 ('tệp', 'Câu nói về file; trả attachment/tệp gửi kèm tin nhắn có thể sai nghĩa trong câu.'),
                 ('bản ghi', 'Record ids là ID bản ghi dữ liệu; định nghĩa bản âm thanh/video không phù hợp câu này.')]
        examples = []
        for term, comment in notes:
            row = next(row for row in matches if any(m['entry']['term'].casefold() == term for m in row['matches']))
            match = next(m for m in row['matches'] if m['entry']['term'].casefold() == term)
            text, start, end = row['text'], match['start'], match['end']
            entry = match['entry']
            display(HTML('<p><b>Câu B:</b> ' + html.escape(text) + '</p>'))
            table(['Phần tra', 'Giá trị'], [['Thuật ngữ / đoạn khớp', f"{entry['term']} [{start}:{end}]"],
                  ['Bản dịch thuật ngữ', entry['translation']], ['Định nghĩa Việt', entry['definition_vi']],
                  ['Định nghĩa Anh', entry['definition_en']], ['Nhận xét ngữ cảnh', comment], ['Mã mẫu', row['sample_id']]])
            examples.append({'sample_id': row['sample_id'], 'text_B': text, 'term': entry['term'], 'start': start, 'end': end, 'translation': entry['translation']})
        self.results.update(stage=5, resources=proof_rows, benchmark_samples=60, benchmark_measurements_per_model=len(teacher['measurement']['measurements']),
                            glossary_examples=examples, lookup_B_unchanged_verified=True, lookup_matches=60,
                            glossary_complete=lookup['package_complete'], glossary_meaning_review_complete=lookup['meaning_review_complete'])

    def delivery(self):
        self.scores('test')
        require(self.handoff['portable'] is False and self.handoff['quality_evaluated'] is True
                and self.handoff['quality_accepted_by_owner'] is True, 'Sai trạng thái bàn giao')
        require(self.ws.pin(self.handoff['decision']['ref']) == self.handoff['decision'], 'Quyết định bàn giao đổi hash')
        decision = json_file(self.ws.path(self.handoff['decision']['ref']), checked=False)
        require(decision['decision'] == 'handoff-A-10-10' and decision['limitations'] == self.handoff['limitations'], 'Quyết định khác handoff')
        pins = []
        for key in ['freeze', 'test', 'test_comparison', 'decision', 'glossary']:
            item = self.handoff[key]
            require(self.ws.pin(item['ref']) == item, 'Handoff khác pin ' + key)
            pins.append([key, item['ref'], item['sha256']])
        for item in self.freeze['evidence'].values():
            require(self.ws.pin(item['ref']) == item, 'Freeze evidence đổi hash')
        table(['Bàn giao cho bước tiếp theo', 'Nội dung'], [['Model', self.handoff['model_ref'] + '/'],
              ['Snapshot cần đủ', ', '.join(self.manifest['files']) + ', manifest.json'], ['Glossary riêng', (self.run / 'lookup/package.json').relative_to(self.root).as_posix()],
              ['Handoff chính thức', (self.run / 'handoff/phase04-handoff.json').relative_to(self.root).as_posix()], ['SHA256 handoff', HANDOFF_SHA],
              ['Đã hoàn tất', 'Thực thi và bàn giao local A10/10 cùng hạn chế'], ['portable=false', 'Còn phụ thuộc file/môi trường local; không phải gói tự chứa'],
              ['Tiếp nhận ứng dụng', 'Chưa có xác nhận App Product đã nhận; UI/API/Phase 4 chưa triển khai']])
        table(['Hồ sơ', 'Ref từ run Phase 3', 'SHA256'], pins)
        note('### Hạn chế đã chấp nhận và phải bàn giao cùng\n' + self.handoff['limitations'])
        note('View đã kiểm/tính lại điểm từ prediction/reference đã lưu và kiểm cùng ID/reference teacher–A. '
             'Không mở corpus test gốc nên chưa xác nhận reference test từ corpus trong lượt đọc này. '
             'Test đã mở ở Phase 2; không dùng test để chọn lại cấu trúc, đổi decoding hoặc sửa glossary. '
             'Cờ quality_accepted_by_owner là quyết định sử dụng cùng hạn chế, không chứng minh A tốt nhất A/B/C/D.')
        self.results.update(stage=6, handoff_sha256=HANDOFF_SHA, direct_handoff_pins=len(pins), portable=False, app_acceptance_confirmed=False)


def show(root, stage):
    report = Report(root)
    {1: report.overview, 2: report.source, 3: report.candidate, 4: report.validation,
     5: report.resources_lookup, 6: report.delivery}[stage]()
    note('### Tổng kết\nNotebook đọc và kiểm kết quả đã lưu; không tạo A, train, sinh bản dịch hoặc đo GPU lại. '
         'Kiểm liên kết code trong freeze không tự xác nhận bytes của mọi bản source lịch sử.')
    return report.results
