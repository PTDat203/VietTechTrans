"""Xuất cùng một nguồn nội dung thành PDF A4 và SVG từng trang; không chạy model."""
import argparse
import html
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

PALETTE = {
    'input': ('#edf3ff', '#3468a0'),
    'process': ('#edf3ff', '#3468a0'),
    'gate': ('#fff3df', '#a66a12'),
    'output': ('#e6f5ef', '#28765c'),
    'limit': ('#fceeee', '#a44b4b'),
}
INK = '#203348'
WIDTH, HEIGHT = A4


def lines(text, width, size, font='Arial'):
    result, current = [], ''
    for word in text.split():
        candidate = f'{current} {word}'.strip()
        if pdfmetrics.stringWidth(candidate, font, size) > width and current:
            result.append(current)
            current = word
        else:
            current = candidate
    if current:
        result.append(current)
    return result


class Page:
    def __init__(self, pdf):
        self.pdf = pdf
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 {WIDTH} {HEIGHT}">',
                    '<rect width="100%" height="100%" fill="white"/>']
        self.boxes = []

    def rect(self, x, top, w, h, fill, stroke, radius=8):
        self.pdf.setFillColor(colors.HexColor(fill))
        self.pdf.setStrokeColor(colors.HexColor(stroke))
        self.pdf.setLineWidth(.8)
        self.pdf.roundRect(x, HEIGHT-top-h, w, h, radius, stroke=1, fill=1)
        self.svg.append(f'<rect x="{x}" y="{top}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width=".8"/>')

    def text(self, text, x, top, size=11, bold=False, color=INK):
        font = 'Arial-Bold' if bold else 'Arial'
        self.pdf.setFont(font, size)
        self.pdf.setFillColor(colors.HexColor(color))
        self.pdf.drawString(x, HEIGHT-top-size, text)
        weight = 'bold' if bold else 'normal'
        self.svg.append(f'<text x="{x}" y="{top+size*.9}" font-family="Arial, sans-serif" font-weight="{weight}" font-size="{size}" fill="{color}">{html.escape(text)}</text>')

    def arrow(self, top, end):
        x=WIDTH/2
        self.pdf.setStrokeColor(colors.HexColor('#768798'))
        self.pdf.setLineWidth(1)
        self.pdf.line(x, HEIGHT-top, x, HEIGHT-end)
        self.pdf.line(x, HEIGHT-end, x-3, HEIGHT-end+4)
        self.pdf.line(x, HEIGHT-end, x+3, HEIGHT-end+4)
        self.svg.append(f'<path d="M{x},{top} V{end} m-3,-4 l3,4 l3,-4" fill="none" stroke="#768798" stroke-width="1"/>')

    def card(self, role, title, text, top, h, compact=False, x=38, w=None):
        w=WIDTH-76 if w is None else w
        fill,stroke=PALETTE[role]
        self.rect(x,top,w,h,fill,stroke)
        title_size=11 if compact else 12
        body_size=10 if compact else 11
        title_lines=lines(title,w-26,title_size,'Arial-Bold')
        body_lines=lines(text,w-26,body_size)
        assert len(title_lines)==1,(title,title_lines)
        needed=(8+title_size+3+len(body_lines)*(body_size+3)
                if compact else 12+title_size+5+len(body_lines)*(body_size+3)+9)
        assert needed<=h,(title,needed,h,body_lines)
        self.text(title,x+13,top+(6 if compact else 9),title_size,True,color=stroke)
        for i,line in enumerate(body_lines):
            self.text(line,x+13,top+title_size+(10 if compact else 15)+i*(body_size+3),body_size)
        self.boxes.append({'title':title,'top':top,'height':h,'needed':needed,'body_lines':len(body_lines),'font_size':body_size})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font-dir',type=Path,default=Path('C:/Windows/Fonts'))
    args=parser.parse_args()
    folder=Path(__file__).resolve().parent
    source=json.loads((folder/'so_do_a4.json').read_text(encoding='utf-8'))
    target=folder/'so_do_phase01_03_a4.pdf'
    # Chỉ tạo bản mới; không ghi đè bản xuất cũ đã được giữ làm bằng chứng.
    assert not target.exists(),target
    pdfmetrics.registerFont(TTFont('Arial',str(args.font_dir/'arial.ttf')))
    pdfmetrics.registerFont(TTFont('Arial-Bold',str(args.font_dir/'arialbd.ttf')))
    pdf=canvas.Canvas(str(target),pagesize=A4,pageCompression=1)
    pdf.setTitle('9th core - Sơ đồ Phase 1, 2, 3 - A4 - 08/12/2026')
    pdf.setAuthor('9th core')
    pdf.setSubject('Bản trình bày hiện hành; giữ nguyên kết quả và bằng chứng lịch sử')
    layout=[]
    for number,item in enumerate(source['pages'],1):
        p=Page(pdf)
        p.text('9TH CORE  /  QUY TRÌNH VÀ KẾT QUẢ',38,25,9,True,color='#53718d')
        p.text(item['title'],38,45,21,True)
        p.text(item['subtitle'],38,76,10.5)
        for label,role,x in [('Đầu vào / xử lý','process',38),('Mốc kiểm','gate',191),('Sản phẩm','output',309),('Còn chờ / giới hạn','limit',418)]:
            p.rect(x,102,8,8,*PALETTE[role],radius=2)
            p.text(label,x+13,99,8.5)
        nodes=item['nodes'];compact=len(nodes)>7
        top=128;gap=6 if compact else 18
        card_h=48 if compact else 72
        linear_nodes=nodes[:-2] if item.get('branch_last_two') else nodes
        for index,(role,title,text) in enumerate(linear_nodes):
            if index:p.arrow(top-gap+1,top-1 if compact else top-4)
            p.card(role,title,text,top,card_h,compact=compact)
            top+=card_h+gap
        if item.get('branch_last_two'):
            # Hai nhánh lấy từ clean đã chốt, không nối dataset vào glossary.
            branch_w=(WIDTH-96)/2
            branch_top=top+12
            middle=top-8
            for x,node in zip((38,58+branch_w),nodes[-2:]):
                center=x+branch_w/2
                pdf.setStrokeColor(colors.HexColor('#768798'))
                pdf.line(WIDTH/2,HEIGHT-(top-gap),WIDTH/2,HEIGHT-middle)
                pdf.line(WIDTH/2,HEIGHT-middle,center,HEIGHT-middle)
                pdf.line(center,HEIGHT-middle,center,HEIGHT-(branch_top-4))
                pdf.line(center,HEIGHT-(branch_top-4),center-3,HEIGHT-(branch_top-8))
                pdf.line(center,HEIGHT-(branch_top-4),center+3,HEIGHT-(branch_top-8))
                p.svg.append(f'<path d="M{WIDTH/2},{top-gap} V{middle} H{center} V{branch_top-4} m-3,-4 l3,4 l3,-4" fill="none" stroke="#768798"/>')
                p.card(*node,branch_top,116,compact=True,x=x,w=branch_w)
            top=branch_top+116+12
        note_top=top+4
        note_lines=lines(item['note'],WIDTH-102,10.3)
        note_h=33+len(note_lines)*13
        assert note_top+note_h<756,(item['id'],note_top,note_h)
        p.rect(38,note_top,WIDTH-76,note_h,'#f5f7fa','#c9d2dc')
        p.text(item['note_title'],51,note_top+9,11,True)
        for i,line in enumerate(note_lines):p.text(line,51,note_top+28+i*13,10.3)
        p.text('Chi tiết: '+item['detail'],38,766,9,True)
        for i,line in enumerate(lines(item['evidence'],WIDTH-76,8.5)):
            p.text(line,38,782+i*11,8.5,color='#506275')
        p.text(f'Mốc nội dung {source["date"]}  |  Bản thuyết minh, không tạo thực nghiệm mới',38,815,8,color='#607083')
        p.text(f'{number} / {len(source["pages"])}',523,815,8)
        p.svg.append('</svg>')
        (folder/(item['id']+'.svg')).write_text('\n'.join(p.svg),encoding='utf-8')
        layout.append({'page':number,'id':item['id'],'boxes':p.boxes,'note_bottom':note_top+note_h})
        pdf.showPage()
    pdf.save()
    (folder/'layout.json').write_text(json.dumps(layout,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Created {len(layout)} A4 pages and SVG sources; no model action.')


if __name__=='__main__':
    main()
