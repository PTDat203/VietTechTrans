"""Xuất một sơ đồ A4 từ JSON; không nạp model hoặc chạy pipeline."""
from pathlib import Path
import json,html,math
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

def main():
 D=Path(__file__).resolve().parent;P=D.parents[1]
 data=json.loads((D/'noi_dung.json').read_text(encoding='utf-8'))
 phase=data['phase'];target=P/f'so_do_phase{phase}.pdf';assert not target.exists(),'Không ghi đè bản xuất đã có'
 W,H=A4;INK='#203348'
 palette={'main':('#EAF1FC','#37679F'),'done':('#E7F5EE','#247653'),'gate':('#FFF3DA','#A46A16'),'note':('#F3F5F8','#64778C')}
 pdfmetrics.registerFont(TTFont('Arial','C:/Windows/Fonts/arial.ttf'));pdfmetrics.registerFont(TTFont('Arial-Bold','C:/Windows/Fonts/arialbd.ttf'))
 pdf=canvas.Canvas(str(target),pagesize=A4,pageCompression=1);pdf.setTitle(f'9th core - Phase {int(phase)} hoàn chỉnh - 09/12/2026');pdf.setAuthor('9th core')
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 {W} {H}">','<rect width="100%" height="100%" fill="white"/>'];texts=[];segments=[];boxes=[]
 def text(s,x,top,size=9.2,bold=False,color=INK):
  font='Arial-Bold' if bold else 'Arial';width=pdfmetrics.stringWidth(s,font,size)
  assert x>=24 and x+width<=W-24 and top>=15 and top+size<H-10,(s,x,width)
  pdf.setFillColor(colors.HexColor(color));pdf.setFont(font,size);pdf.drawString(x,H-top-size,s)
  svg.append(f'<text x="{x}" y="{top+size}" font-family="Arial,sans-serif" font-size="{size}" font-weight="{"bold" if bold else "normal"}" fill="{color}">{html.escape(s)}</text>')
  texts.append(dict(text=s,x=x,top=top,width=width,height=size))
 def para(s,x,top,width,size):
  lines=[]
  for par in s.split('\n'):
   line=''
   for word in par.split():
    nxt=(line+' '+word).strip()
    if line and pdfmetrics.stringWidth(nxt,'Arial',size)>width:lines.append(line);line=word
    else:line=nxt
   lines.append(line)
  for i,line in enumerate(lines):text(line,x,top+i*size*1.3,size)
  return len(lines)*size*1.3
 def rect(x,top,width,height,role):
  fill,stroke=palette[role];radius=min(7,width/3,height/3)
  pdf.setFillColor(colors.HexColor(fill));pdf.setStrokeColor(colors.HexColor(stroke));pdf.setLineWidth(.8);pdf.roundRect(x,H-top-height,width,height,radius,fill=1,stroke=1)
  svg.append(f'<rect x="{x}" y="{top}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width=".8"/>')
  boxes.append(dict(x=x,top=top,width=width,height=height,role=role))
 def segment(a,b):
  pdf.setStrokeColor(colors.HexColor('#73879D'));pdf.setLineWidth(.9);pdf.line(a[0],H-a[1],b[0],H-b[1]);svg.append(f'<path d="M{a[0]},{a[1]} L{b[0]},{b[1]}" stroke="#73879D" fill="none" stroke-width=".9"/>');segments.append([a,b])
 def arrow(a,b):
  segment(a,b);angle=math.atan2(b[1]-a[1],b[0]-a[0])
  for sign in [-1,1]:segment((b[0]-4*math.cos(angle)+sign*2*math.sin(angle),b[1]-4*math.sin(angle)-sign*2*math.cos(angle)),b)
 text(f'9TH CORE  /  PHASE {int(phase)}  /  NOTEBOOK BỘ 09',34,22,9,True,'#53718D');text(data['title'],34,39,21,True)
 text(data['subtitle'],34,70,10)
 for x,role,label in [(34,'main','Đầu vào / xử lý'),(225,'gate','Kiểm / giới hạn'),(410,'done','Kết quả đã có')]:rect(x,94,8,8,role);text(label,x+14,90,8.7)
 for i,card in enumerate(data['cards']):
  top,height,role=card['top'],card['height'],card['role'];rect(34,top,W-68,height,role);text(card['title'],45,top+8,11,True,palette[role][1])
  size=card.get('size',9.2);body_top=card.get('body_top',27)
  used=para(card['body'],45,top+body_top,W-90,size)
  assert body_top+used<=height-5,(card['title'],used,height)
  if card.get('mapping'):
   mapping=card['mapping'];text('Teacher:',45,top+66,9.2,True);text('A10/10:',45,top+98,9.2,True)
   for dest,source in enumerate(mapping):
    x=135+dest*38;rect(x,top+63,28,15,'main');text(str(source),x+8,top+64,9.5,True)
    arrow((x+14,top+79),(x+14,top+91));rect(x,top+95,28,15,'done');text(str(dest),x+8,top+96,9.5,True)
   used2=para(card['mapping_note'],45,top+119,W-90,8.8);assert 119+used2<=height-5
  if i<5:arrow((W/2,top+height),(W/2,data['cards'][i+1]['top']-4))
 note=data['note'];rect(34,note['top'],W-68,note['height'],'note');text('Giới hạn cần giữ',45,note['top']+6,10,True,palette['note'][1])
 used=para(note['body'],45,note['top']+24,W-90,note.get('size',8.8));assert 24+used<=note['height']-5,(used,note)
 text('Nguồn: report/manifest đã lưu; xem README và COMPLETION của phase.',34,809,8)
 text('09/12/2026  |  A4 dọc  |  Một sơ đồ, sáu mốc; không chạy lại model hoặc dữ liệu.',34,823,8)
 pdf.showPage();pdf.save();svg.append('</svg>')
 (D/f'so_do_phase{phase}.svg').write_text('\n'.join(svg),encoding='utf-8')
 (D/'layout.json').write_text(json.dumps(dict(text=texts,segments=segments,boxes=boxes),ensure_ascii=False,indent=2),encoding='utf-8')
 print(f'Created Phase {phase}: one complete A4 diagram, six milestones.')
if __name__=='__main__':main()
