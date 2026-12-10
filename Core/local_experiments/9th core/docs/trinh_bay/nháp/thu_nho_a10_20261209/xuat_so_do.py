"""Sơ đồ A4 mapping teacher12/12 -> A10/10, chỉ đọc metadata đã lưu."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ast
import hashlib
import html
import json
import math
import re

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

D = Path(__file__).resolve().parent
ROOT = D.parents[2]
E = ROOT / 'artifacts/phase03/shrinking-diagram-20261209-001'
W, H = A4
INK = '#203348'
COLORS = {'source': ('#EAF1FC', '#37679F'), 'target': ('#E7F5EE', '#247653'),
          'drop': ('#FCEEEE', '#B04545'), 'neutral': ('#F2F5F8', '#63758A'),
          'limit': ('#FFF3DA', '#A46A16')}


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(4*1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


class Drawing:
    def __init__(self, pdf):
        self.pdf = pdf
        self.texts, self.lines, self.mappings = [], [], []
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 {W} {H}">', '<rect width="100%" height="100%" fill="white"/>']

    def text(self, value, x, top, size=10.5, bold=False, color=INK):
        font = 'Arial-Bold' if bold else 'Arial'
        width = pdfmetrics.stringWidth(value, font, size)
        assert x >= 24 and x+width <= W-24 and top >= 15 and top+size <= H-12, value
        self.pdf.setFillColor(colors.HexColor(color))
        self.pdf.setFont(font, size)
        self.pdf.drawString(x, H-top-size, value)
        self.svg.append(f'<text x="{x}" y="{top+size}" font-family="Arial,sans-serif" font-size="{size}" font-weight="{"bold" if bold else "normal"}" fill="{color}">{html.escape(value)}</text>')
        self.texts.append({'text': value, 'x': x, 'top': top, 'width': width, 'height': size})

    def paragraph(self, value, x, top, width, size=10.2, color=INK):
        rows = []
        for paragraph in value.split('\n'):
            line = ''
            for word in paragraph.split():
                new = (line+' '+word).strip()
                if line and pdfmetrics.stringWidth(new, 'Arial', size) > width:
                    rows.append(line)
                    line = word
                else:
                    line = new
            rows.append(line)
        for i, row in enumerate(rows):
            self.text(row, x, top+i*size*1.34, size, color=color)
        return len(rows)*size*1.34

    def rect(self, x, top, width, height, role, radius=6):
        fill, stroke = COLORS[role]
        self.pdf.setFillColor(colors.HexColor(fill))
        self.pdf.setStrokeColor(colors.HexColor(stroke))
        self.pdf.setLineWidth(.8)
        self.pdf.roundRect(x, H-top-height, width, height, radius, fill=1, stroke=1)
        self.svg.append(f'<rect x="{x}" y="{top}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width=".8"/>')

    def arrow(self, start, end, color='#6D8197'):
        x0, y0 = start
        x, y = end
        angle = math.atan2(y-y0, x-x0)
        head = [(x-5*math.cos(angle)+2.5*math.sin(angle), y-5*math.sin(angle)-2.5*math.cos(angle)),
                (x,y), (x-5*math.cos(angle)-2.5*math.sin(angle), y-5*math.sin(angle)+2.5*math.cos(angle))]
        self.pdf.setStrokeColor(colors.HexColor(color))
        self.pdf.setLineWidth(1)
        self.pdf.line(x0,H-y0,x,H-y)
        self.pdf.line(head[0][0],H-head[0][1],x,H-y)
        self.pdf.line(x,H-y,head[2][0],H-head[2][1])
        self.svg.append(f'<path d="M{x0},{y0} L{x},{y} M{head[0][0]},{head[0][1]} L{x},{y} L{head[2][0]},{head[2][1]}" fill="none" stroke="{color}" stroke-width="1"/>')
        self.lines.append([start,end])

    def card(self, x, top, width, height, role, title, body):
        self.rect(x,top,width,height,role)
        self.text(title,x+11,top+9,10.8,True,COLORS[role][1])
        used = self.paragraph(body,x+11,top+30,width-22,10.1)
        assert 30+used+7 <= height, (title,used,height)

    def stack(self, x, width, side, mapping):
        self.rect(x,174,width,341,'neutral')
        self.text('ENCODER (mã hóa)' if side=='encoder' else 'DECODER (giải mã)',x+12,183,11.5,True)
        source_x, target_x = x+12, x+width-87
        self.text('Teacher: 12',source_x,210,10,True,COLORS['source'][1])
        self.text('A: 10',target_x,210,10,True,COLORS['target'][1])
        row_top, pitch, height = 236,22,18
        for source in range(12):
            top = row_top+source*pitch
            role = 'source' if source in mapping else 'drop'
            self.rect(source_x,top,75,height,role,4)
            self.text(f'Block {source}' if source in mapping else f'Block {source}: BỎ',source_x+7,top+3,9.5,True,COLORS[role][1])
        for target, source in enumerate(mapping):
            top = row_top+target*pitch
            self.rect(target_x,top,75,height,'target',4)
            self.text(f'Block {target}',target_x+10,top+3,9.5,True,COLORS['target'][1])
            start, end = (source_x+75,row_top+source*pitch+height/2),(target_x,top+height/2)
            self.arrow(start,end)
            self.mappings.append({'side':side,'source':source,'target':target,'start':start,'end':end})


def main():
    target = D/'teacher_12_12_thanh_A10_10_a4.pdf'
    assert not target.exists(), 'Không ghi đè bản xuất đã có; dùng phiên mới.'
    E.mkdir(parents=True,exist_ok=True)
    if not (E/'before.json').exists():
        files = [p for name in ['src','configs','notebooks','docs'] for p in (ROOT/name).rglob('*') if p.is_file() and not p.is_relative_to(D)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            hashes = dict(zip([p.relative_to(ROOT).as_posix() for p in files],pool.map(sha,files)))
        metadata = {}
        for name in ['data','jobs','exports','models','checkpoints']:
            if not (ROOT/name).exists():
                continue
            for p in (ROOT/name).rglob('*'):
                if p.is_file():
                    stat = p.stat()
                    metadata[p.relative_to(ROOT).as_posix()] = [stat.st_size,stat.st_mtime_ns]
        save(E/'before.json',{'sha256':hashes,'metadata':metadata})
        for ref in ['docs/trinh_bay/README.md','docs/phase03/README.md']:
            path=E/'before'/ref
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes((ROOT/ref).read_bytes())
    run = ROOT/'jobs/phase03/a10-10-20261207-001'
    config = json.loads((ROOT/'configs/phase03/candidate-a.json').read_text(encoding='utf-8'))
    manifest = json.loads((run/'candidate/manifest.json').read_text(encoding='utf-8'))
    verification = json.loads((run/'verification/report.json').read_text(encoding='utf-8'))
    expected = [0,1,2,4,5,6,7,9,10,11]
    assert config['mapping'] == manifest['mapping'] == {'encoder':expected,'decoder':expected}
    assert manifest['candidate']=='A-10-10' and manifest['synthetic'] is False
    assert manifest['copy_verification']['technical_verified'] is verification['copy_verification']['technical_verified'] is True
    tree = ast.parse((ROOT/'src/core9/phase03/transfer.py').read_text(encoding='utf-8'))
    constant = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='A_LAYERS' for t in node.targets))
    assert list(constant)==expected
    key_mapping = manifest['copy_verification']['key_mapping']
    for dest, source in key_mapping.items():
        m = re.fullmatch(r'(encoder|decoder)\.block\.(\d+)\.(.+)',dest)
        assert source == (f'{m[1]}.block.{expected[int(m[2])]}.{m[3]}' if m else dest)
    source_config = json.loads((ROOT/'jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/config.json').read_text(encoding='utf-8'))
    target_config = json.loads((run/'candidate/config.json').read_text(encoding='utf-8'))
    assert source_config['num_layers']==source_config['num_decoder_layers']==12
    assert target_config['num_layers']==target_config['num_decoder_layers']==10
    assert source_config['d_model']==target_config['d_model']==768
    facts={'run_id':config['run_id'],'source_model':'Teacher merged ORIGINAL 12/12','target_model':'A10/10',
           'mapping':config['mapping'],'dropped_source_indices':[3,8],'index_starts_at':0,
           'key_mapping_entries_checked':len(key_mapping),'historical_copy_verification':True,
           'model_loaded':False,'weight_transfer_reexecuted':False,'new_training':False,
           'manifest_ref':(run/'candidate/manifest.json').relative_to(ROOT).as_posix(),
           'manifest_sha256':sha(run/'candidate/manifest.json'),
           'example_key_mapping':{'target':'encoder.block.3.layer.0.SelfAttention.q.weight','source':key_mapping['encoder.block.3.layer.0.SelfAttention.q.weight']}}
    save(D/'nguon_mapping.json',facts)
    pdfmetrics.registerFont(TTFont('Arial','C:/Windows/Fonts/arial.ttf'))
    pdfmetrics.registerFont(TTFont('Arial-Bold','C:/Windows/Fonts/arialbd.ttf'))
    pdf=canvas.Canvas(str(target),pagesize=A4,pageCompression=1)
    pdf.setTitle('9th core - Thu nhỏ teacher 12/12 thành A10/10 - A4 - 09/12/2026')
    pdf.setAuthor('9th core')
    p=Drawing(pdf)
    p.text('9TH CORE  /  PHASE 3  /  GIẢM BLOCK VÀ KẾ THỪA TRỌNG SỐ',34,23,9,True,'#53718D')
    p.text('Teacher 12/12 → A10/10',34,43,23,True)
    p.paragraph('Từ teacher ORIGINAL đã merge LoRA, tạo model nhỏ hơn bằng giảm block và chép trọng số.',34,80,W-68,10.5)
    for x,role,label in [(34,'source','Block nguồn được giữ'),(221,'drop','Block bị bỏ'),(370,'target','Block của A10/10')]:
        p.rect(x,119,9,9,role,2)
        p.text(label,x+15,115,9)
    p.text('1. Block nào được giữ và chuyển sang đâu?',34,146,12,True)
    p.text('Index bắt đầu từ 0. Mỗi mũi tên: chép trọng số nguồn → block đích.',34,162,9.3)
    panel=(W-86)/2
    p.stack(34,panel,'encoder',expected)
    p.stack(52+panel,panel,'decoder',expected)
    p.text('Cả hai phía cùng giữ: 0, 1, 2, 4, 5, 6, 7, 9, 10, 11.',34,530,10.3)
    p.text('Bỏ index 3 và 8 = block thứ 4 và thứ 9 nếu đếm từ 1.',34,547,10.3,False,COLORS['drop'][1])
    p.text('2. Chép trọng số như thế nào?',34,575,12,True)
    card_w=(W-92)/3
    p.card(34,601,card_w,88,'source','1. Chọn đúng nguồn','Teacher block 4 → A block 3, ở cả encoder và decoder.')
    p.card(46+card_w,601,card_w,88,'target','2. Chép nguyên tensor','Giữ kích thước và kiểu số F16/F32; không cộng hoặc lấy trung bình.')
    p.card(58+2*card_w,601,card_w,88,'neutral','3. Giữ phần còn lại','Giữ tokenizer, embedding dùng chung và lm_head riêng.')
    p.card(34,707,W-68,66,'limit','Giới hạn và bảo toàn','Tạo một model đích riêng; teacher gốc giữ nguyên. Không train lại hoặc sinh nhãn teacher. Chép đúng không bảo đảm chất lượng dịch giữ nguyên.')
    p.text('Nguồn: cấu hình candidate-a, manifest và báo cáo kiểm kế thừa (xem README).',34,789,8.5)
    p.text('09/12/2026  |  Sơ đồ giải thích; không tạo hoặc chạy lại model.',34,809,8)
    pdf.showPage()
    pdf.save()
    p.svg.append('</svg>')
    (D/'teacher_12_12_thanh_A10_10_a4.svg').write_text('\n'.join(p.svg),encoding='utf-8')
    save(D/'layout.json',{'text':p.texts,'connector_segments':p.lines,'block_mappings':p.mappings})
    print('Created one A4 page and SVG; 20 block-copy arrows; no model operation.')


if __name__=='__main__':
    main()
