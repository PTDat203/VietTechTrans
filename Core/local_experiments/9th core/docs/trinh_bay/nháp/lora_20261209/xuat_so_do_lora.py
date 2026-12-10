"""Tạo hai sơ đồ A4 PDF/SVG từ metadata LoRA đã lưu; không nạp model."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import html
import json
import math

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from pypdf import PdfReader, PdfWriter

D = Path(__file__).resolve().parent
ROOT = D.parents[2]
E = ROOT / 'artifacts/phase02/lora-diagrams-20261209-001'
W, H = A4
PALETTE = {'base': ('#F1F4F7', '#63758A'), 'learn': ('#E7F5EE', '#247653'),
           'flow': ('#EAF1FC', '#37679F'), 'limit': ('#FFF3DA', '#A46A16')}
INK = '#203348'


def sha(path):
    result = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def wrap(text, width, size, bold=False):
    font = 'Arial-Bold' if bold else 'Arial'
    output = []
    for paragraph in text.split('\n'):
        line = ''
        for word in paragraph.split():
            new = (line + ' ' + word).strip()
            if pdfmetrics.stringWidth(new, font, size) > width and line:
                output.append(line)
                line = word
            else:
                line = new
        output.append(line)
    return output


class Page:
    def __init__(self, pdf, number, title, subtitle):
        self.pdf, self.number = pdf, number
        self.texts, self.routes = [], []
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 {W} {H}">',
                    '<rect width="100%" height="100%" fill="white"/>']
        self.text('9TH CORE  /  PHASE 2  /  FINE-TUNE BẰNG LORA', 34, 23, 9, True, '#53718D')
        self.text(title, 34, 43, 23, True)
        self.paragraph(subtitle, 34, 79, W - 68, 10.5)

    def text(self, value, x, top, size=11, bold=False, color=INK):
        font = 'Arial-Bold' if bold else 'Arial'
        width = pdfmetrics.stringWidth(value, font, size)
        assert x >= 24 and x + width <= W - 24, (value, x, width)
        assert top >= 15 and top + size <= H - 12, (value, top)
        self.pdf.setFillColor(colors.HexColor(color))
        self.pdf.setFont(font, size)
        self.pdf.drawString(x, H - top - size, value)
        self.svg.append(f'<text x="{x}" y="{top + size}" font-family="Arial, sans-serif" font-size="{size}" font-weight="{"bold" if bold else "normal"}" fill="{color}">{html.escape(value)}</text>')
        self.texts.append({'text': value, 'x': x, 'top': top, 'width': width, 'height': size, 'size': size})

    def paragraph(self, value, x, top, width, size=10.5, bold=False, color=INK, leading=None):
        leading = leading or size * 1.34
        lines = wrap(value, width, size, bold)
        for i, line in enumerate(lines):
            self.text(line, x, top + i * leading, size, bold, color)
        return len(lines) * leading

    def rect(self, x, top, width, height, role, radius=8):
        fill, border = PALETTE[role]
        self.pdf.setFillColor(colors.HexColor(fill))
        self.pdf.setStrokeColor(colors.HexColor(border))
        self.pdf.setLineWidth(.9)
        self.pdf.roundRect(x, H - top - height, width, height, radius, fill=1, stroke=1)
        self.svg.append(f'<rect x="{x}" y="{top}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{border}" stroke-width=".9"/>')

    def card(self, x, top, width, height, role, title, body='', size=10.5, title_size=11.5):
        self.rect(x, top, width, height, role)
        self.paragraph(title, x + 12, top + 8, width - 24, title_size, True, PALETTE[role][1])
        if body:
            used = self.paragraph(body, x + 12, top + 29, width - 24, size)
            assert 29 + used + 7 <= height, (title, used, height)

    def arrow(self, points, head=True):
        path = self.pdf.beginPath()
        path.moveTo(points[0][0], H - points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, H - y)
        self.pdf.setStrokeColor(colors.HexColor('#6D8197'))
        self.pdf.setLineWidth(1.25)
        self.pdf.drawPath(path)
        svg_path = 'M' + ' L'.join(f'{x},{y}' for x, y in points)
        if head:
            (x0, y0), (x, y) = points[-2:]
            angle = math.atan2(y - y0, x - x0)
            tip = [(x - 6 * math.cos(angle) + 3 * math.sin(angle), y - 6 * math.sin(angle) - 3 * math.cos(angle)),
                   (x, y), (x - 6 * math.cos(angle) - 3 * math.sin(angle), y - 6 * math.sin(angle) + 3 * math.cos(angle))]
            p = self.pdf.beginPath()
            p.moveTo(tip[0][0], H - tip[0][1])
            for a, b in tip[1:]:
                p.lineTo(a, H - b)
            self.pdf.drawPath(p)
            svg_path += ' M' + ' L'.join(f'{a},{b}' for a, b in tip)
        self.svg.append(f'<path d="{svg_path}" fill="none" stroke="#6D8197" stroke-width="1.25"/>')
        self.routes.extend(zip(points, points[1:]))

    def plus(self, x, y):
        self.pdf.setStrokeColor(colors.HexColor('#37679F'))
        self.pdf.setFillColor(colors.white)
        self.pdf.circle(x, H - y, 12, fill=1, stroke=1)
        self.pdf.line(x - 5, H - y, x + 5, H - y)
        self.pdf.line(x, H - y - 5, x, H - y + 5)
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="12" fill="white" stroke="#37679F"/><path d="M{x-5},{y}h10 M{x},{y-5}v10" stroke="#37679F"/>')

    def finish(self, filename):
        self.text('Nguồn kỹ thuật, cấu hình và phạm vi xác nhận: xem README trong bộ LoRA.', 34, 786, 8.5)
        self.text('09/12/2026  |  Bản giải thích; không tạo thực nghiệm model mới.', 34, 805, 8)
        self.text(f'{self.number} / 2', 531, 805, 8)
        self.svg.append('</svg>')
        (D / filename).write_text('\n'.join(self.svg), encoding='utf-8')
        # Check orthogonal connector centerlines against all drawn text rectangles.
        for start, end in self.routes:
            for t in self.texts:
                l, r = t['x'] - 1, t['x'] + t['width'] + 1
                top, bottom = t['top'] - 1, t['top'] + t['height'] + 2
                if start[1] == end[1]:
                    crossed = top < start[1] < bottom and max(min(start[0], end[0]), l) < min(max(start[0], end[0]), r)
                else:
                    assert start[0] == end[0]
                    crossed = l < start[0] < r and max(min(start[1], end[1]), top) < min(max(start[1], end[1]), bottom)
                assert not crossed, ('Connector/text collision', t['text'], start, end)
        return {'page': self.number, 'text': self.texts, 'connector_segments': self.routes}


def main():
    E.mkdir(parents=True, exist_ok=True)
    target = D / 'lora_co_che_va_vi_tri_a4.pdf'
    assert not target.exists(), 'Không ghi đè bản PDF đã xuất; tạo phiên mới.'
    if not (E / 'before.json').exists():
        refs = [p for folder in ['src', 'configs', 'notebooks', 'docs'] for p in (ROOT / folder).rglob('*')
                if p.is_file() and not p.is_relative_to(D)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            old_hashes = dict(zip([p.relative_to(ROOT).as_posix() for p in refs], pool.map(sha, refs)))
        metadata = {}
        for folder in ['data', 'jobs', 'exports', 'models', 'checkpoints']:
            if not (ROOT / folder).exists():
                continue
            for p in (ROOT / folder).rglob('*'):
                if p.is_file():
                    s = p.stat()
                    metadata[p.relative_to(ROOT).as_posix()] = [s.st_size, s.st_mtime_ns]
        save(E / 'before.json', {'sha256': old_hashes, 'metadata': metadata})
        for ref in ['docs/trinh_bay/README.md', 'docs/phase02/README.md']:
            p = E / 'before' / ref
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes((ROOT / ref).read_bytes())

    run = ROOT / 'jobs/phase02/r4-teacher-cmd-20261204-001'
    selection = json.loads((run / 'release/selection.json').read_text(encoding='utf-8'))
    handoff = json.loads((run / 'release/test-source-v2/phase03-handoff.json').read_text(encoding='utf-8'))
    config = handoff['teacher_config']
    model = json.loads((run / 'release/teacher-merged/config.json').read_text(encoding='utf-8'))
    adapter_path = run / selection['evidence']['checkpoint']['ref'] / 'adapter_config.state'
    adapter = json.loads(adapter_path.read_text(encoding='utf-8'))
    names = adapter['trainable']
    modules = {name.split('.lora_')[0] for name in names}
    families = Counter('encoder_self' if '.encoder.' in name else 'decoder_cross' if '.EncDecAttention.' in name else 'decoder_self' for name in modules)
    assert config['lora']['target_modules'] == ['q', 'v'] and config['lora']['r'] == 4 and config['lora']['alpha'] == 8
    assert config['lora']['dropout'] == 0 and config['lora']['bias'] == 'none'
    assert model['num_layers'] == model['num_decoder_layers'] == 12
    assert model['d_model'] == model['d_kv'] * model['num_heads'] == 768
    assert len(names) == 144 and len(modules) == 72 and set(families.values()) == {24}
    assert all(name.endswith(('.q', '.v')) for name in modules)
    assert all(sum(n.startswith(m + '.lora_') for n in names) == 2 for m in modules)
    facts = {'run_id': handoff['run_id'], 'lora': config['lora'], 'model_dimensions': {k: model[k] for k in ['d_model', 'd_kv', 'num_heads', 'num_layers', 'num_decoder_layers']},
             'adapter_modules': len(modules), 'trainable_matrices': len(names), 'module_families': dict(families),
             'adapter_metadata_ref': adapter_path.relative_to(ROOT).as_posix(), 'adapter_metadata_sha256': sha(adapter_path),
             'source_loader': 'src/core9/phase02/local_model.py:143-156', 'no_optimality_claim': True,
             'references': ['https://huggingface.co/docs/peft/main/en/conceptual_guides/lora', 'https://huggingface.co/docs/transformers/model_doc/t5']}
    save(D / 'nguon_va_cau_hinh.json', facts)
    pdfmetrics.registerFont(TTFont('Arial', 'C:/Windows/Fonts/arial.ttf'))
    pdfmetrics.registerFont(TTFont('Arial-Bold', 'C:/Windows/Fonts/arialbd.ttf'))
    pdf = canvas.Canvas(str(target), pagesize=A4, pageCompression=1)
    pdf.setTitle('9th core - LoRA: cơ chế và vị trí q/v - A4 - 09/12/2026')
    pdf.setAuthor('9th core')
    pages = []

    p = Page(pdf, 1, 'LoRA hoạt động thế nào?', 'Giữ trọng số nền; học phần điều chỉnh nhỏ, rồi gộp khi xuất model.')
    p.rect(34, 119, 9, 9, 'base', 2)
    p.text('W gốc: giữ cố định', 50, 115, 9.5)
    p.rect(264, 119, 9, 9, 'learn', 2)
    p.text('A/B của LoRA: được học', 280, 115, 9.5)
    p.text('1. Khi fine-tune: cùng đầu vào, hai nhánh tính toán', 34, 150, 12, True)
    p.card(34, 224, 89, 70, 'flow', 'Đầu vào x', 'biểu diễn số', 9.2, 10.5)
    p.card(167, 186, 225, 64, 'base', 'Trọng số nền W', 'Giữ cố định khi train', 11, 12)
    p.card(167, 282, 65, 64, 'learn', 'A', '768 → 4\nthu gọn', 9, 12)
    p.card(247, 282, 65, 64, 'learn', 'B', '4 → 768\nmở lại', 9, 12)
    p.card(327, 282, 65, 64, 'flow', '× 2', 'alpha/r\n= 8/4', 9, 12)
    p.card(486, 225, 75, 68, 'flow', 'Đầu ra y', 'đưa tới\nlớp sau', 9.5, 10.5)
    p.arrow([(123, 259), (145, 259)], False)
    p.arrow([(145, 259), (145, 218), (167, 218)])
    p.arrow([(145, 259), (145, 314), (167, 314)])
    p.arrow([(232, 314), (247, 314)])
    p.arrow([(312, 314), (327, 314)])
    p.arrow([(392, 218), (444, 218), (444, 247)])
    p.arrow([(392, 314), (444, 314), (444, 271)])
    p.plus(444, 259)
    p.arrow([(456, 259), (486, 259)])
    p.paragraph('Ví dụ một phép chiếu q hoặc v: 768 → 4 → 768. Chỉ A/B được cập nhật.', 34, 359, W - 68, 10)
    p.card(34, 382, W - 68, 60, 'flow', 'y = W x + 2 × B(Ax)', 'Dự án dùng r=4, alpha=8 nên hệ số alpha/r=2; dropout=0.', 10.2, 16)
    half = (W - 88) / 2
    p.card(34, 458, half, 104, 'learn', 'Train học gì?', 'Model dùng cặp câu và bản dịch mẫu để tính loss (mức sai lệch). Chỉ tham số A/B được điều chỉnh; W giữ nguyên.', 10.3, 11.5)
    p.card(54 + half, 458, half, 104, 'base', 'W vẫn tham gia tính toán', 'Giữ cố định nghĩa là không cập nhật W. Nhánh nền và nhánh LoRA cùng góp vào đầu ra.', 10.3, 11.2)
    p.text('2. Khi xuất model: merge gộp phần đã học', 34, 583, 12, True)
    p.card(34, 612, W - 68, 70, 'flow', 'W_merged = W + 2 × B A', 'Xuất snapshot ORIGINAL đầy đủ; khi dùng đúng snapshot không cần adapter rời.', 10.3, 15)
    p.card(34, 700, W - 68, 66, 'limit', 'Giới hạn cần nhớ', 'Merge không train thêm. Làm tròn số có thể làm đầu ra khác nhau. Fine-tune thành công không tự chứng minh chất lượng dịch tăng.', 10.1, 11)
    pages.append(p.finish('01_co_che_lora_a4.svg'))
    pdf.showPage()

    p = Page(pdf, 2, 'LoRA được gắn ở đâu?', 'Cấu hình đã dùng: q/v ở encoder và decoder của EnViT5, chưa chứng minh tối ưu.')
    p.rect(34, 119, 9, 9, 'learn', 2)
    p.text('Có LoRA: chỉ A/B được học', 50, 115, 9)
    p.rect(295, 119, 9, 9, 'base', 2)
    p.text('Không có LoRA: W giữ cố định', 311, 115, 9)
    p.text('1. Một cụm tự chú ý (self-attention)', 34, 147, 12, True)
    p.card(34, 233, 86, 60, 'flow', 'Dữ liệu', 'đầu vào', 9.2, 10.5)
    for top, label, role in [(183, 'q + LoRA', 'learn'), (243, 'k', 'base'), (303, 'v + LoRA', 'learn')]:
        p.rect(176, top, 90, 40, role)
        p.text(label, 187, top + 12, 10.5, True, PALETTE[role][1])
    p.card(322, 226, 112, 74, 'flow', 'Chú ý', 'trộn thông tin\ntừ q, k, v', 9.3, 11)
    p.rect(456, 238, 42, 50, 'base')
    p.text('o', 472, 254, 12, True)
    p.arrow([(120, 263), (145, 263)], False)
    p.arrow([(145, 263), (145, 203), (176, 203)])
    p.arrow([(145, 263), (176, 263)])
    p.arrow([(145, 263), (145, 323), (176, 323)])
    p.arrow([(266, 203), (295, 203), (295, 243), (322, 243)])
    p.arrow([(266, 263), (322, 263)])
    p.arrow([(266, 323), (295, 323), (295, 283), (322, 283)])
    p.arrow([(434, 263), (456, 263)])
    p.arrow([(498, 263), (549, 263)])
    p.text('ra', 534, 276, 10)
    p.paragraph('q/k/v/o là các phép chiếu: tạo truy vấn / khóa / giá trị / đầu ra.\nMàu xanh: thêm A/B vào Wq hoặc Wv; W gốc vẫn giữ cố định khi train.', 34, 358, W - 68, 9.5)
    p.text('2. Gắn q/v ở cả ba cụm attention của T5', 34, 408, 12, True)
    for top, left, kind, right in [
        (438, 'Encoder (mã hóa) · 12 block', 'Tự chú ý (self-attention)', 'q/k/v: biểu diễn encoder'),
        (508, 'Decoder (giải mã) · 12 block', 'Tự chú ý (self-attention)', 'q/k/v: biểu diễn decoder'),
        (578, 'Decoder (giải mã) · 12 block', 'Chú ý chéo (cross-attention)', 'q: decoder; k/v: đầu ra encoder')]:
        p.rect(34, top, W - 68, 62, 'flow')
        p.text(left, 46, top + 8, 11, True)
        p.text(kind, 46, top + 31, 10)
        p.text(right, 236, top + 9, 10.1)
        p.text('2 vị trí LoRA mỗi block', 236, top + 32, 10, True, PALETTE['learn'][1])
    p.text('FFN (mạng truyền thẳng), embedding và lm_head: không gắn LoRA.', 34, 653, 9.4)
    p.card(34, 679, W - 68, 88, 'limit', 'Đã chọn không có nghĩa đã chứng minh tối ưu',
           'Đã chọn: q/v, r=4, alpha=8 trên 72 vị trí (144 ma trận A/B).\nChưa có so sánh thực nghiệm để kết luận q/v tốt nhất so với k/o hoặc các lựa chọn khác.', 10.1, 11)
    pages.append(p.finish('02_vi_tri_qv_envit5_a4.svg'))
    pdf.showPage()
    pdf.save()
    reader = PdfReader(target)
    for index, name in enumerate(['01_co_che_lora_a4.pdf', '02_vi_tri_qv_envit5_a4.pdf']):
        writer = PdfWriter()
        writer.add_page(reader.pages[index])
        with (D / name).open('wb') as f:
            writer.write(f)
    save(D / 'layout.json', pages)
    print('Created 2 A4 pages, 2 individual PDFs and 2 SVGs. Metadata only; no model action.')


if __name__ == '__main__':
    main()
