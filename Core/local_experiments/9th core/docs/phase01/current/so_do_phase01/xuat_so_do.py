"""Vẽ một sơ đồ Phase 1 A4; chỉ đọc thông tin đã chốt, không gọi pipeline."""
from pathlib import Path
import html,json,math
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

D=Path(__file__).resolve().parent;P=D.parents[1];ROOT=P.parents[1]
W,H=A4
INK='#203348'
PALETTE={'main':('#EAF1FC','#37679F'),'done':('#E7F5EE','#247653'),'partial':('#FFF3DA','#A46A16'),'note':('#F3F5F8','#64778C')}

def main():
 target=P/'so_do_phase01.pdf'
 assert not target.exists(),'Không ghi đè bản xuất đã có'
 pdfmetrics.registerFont(TTFont('Arial','C:/Windows/Fonts/arial.ttf'))
 pdfmetrics.registerFont(TTFont('Arial-Bold','C:/Windows/Fonts/arialbd.ttf'))
 pdf=canvas.Canvas(str(target),pagesize=A4,pageCompression=1)
 pdf.setTitle('9th core - Phase 1 hoàn chỉnh - 09/12/2026')
 pdf.setAuthor('9th core')
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 {W} {H}">','<rect width="100%" height="100%" fill="white"/>']
 texts=[];segments=[];boxes=[]
 def text(s,x,top,size=9.5,bold=False,color=INK):
  font='Arial-Bold' if bold else 'Arial';width=pdfmetrics.stringWidth(s,font,size)
  assert x>=24 and x+width<=W-24 and top>=15 and top+size<H-10,s
  pdf.setFillColor(colors.HexColor(color));pdf.setFont(font,size);pdf.drawString(x,H-top-size,s)
  svg.append(f'<text x="{x}" y="{top+size}" font-family="Arial,sans-serif" font-size="{size}" font-weight="{"bold" if bold else "normal"}" fill="{color}">{html.escape(s)}</text>')
  texts.append(dict(text=s,x=x,top=top,width=width,height=size))
 def para(s,x,top,width,size=9.5):
  lines=[]
  for par in s.split('\n'):
   line=''
   for word in par.split():
    nextline=(line+' '+word).strip()
    if line and pdfmetrics.stringWidth(nextline,'Arial',size)>width:lines.append(line);line=word
    else:line=nextline
   lines.append(line)
  for i,line in enumerate(lines):text(line,x,top+i*size*1.3,size)
  return len(lines)*size*1.3
 def rect(x,top,width,height,role):
  fill,stroke=PALETTE[role]
  pdf.setFillColor(colors.HexColor(fill));pdf.setStrokeColor(colors.HexColor(stroke));pdf.setLineWidth(.8)
  radius=min(7,width/3,height/3)
  pdf.roundRect(x,H-top-height,width,height,radius,fill=1,stroke=1)
  svg.append(f'<rect x="{x}" y="{top}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width=".8"/>')
  boxes.append(dict(x=x,top=top,width=width,height=height,role=role))
 def segment(a,b):
  pdf.setStrokeColor(colors.HexColor('#73879D'));pdf.setLineWidth(.9);pdf.line(a[0],H-a[1],b[0],H-b[1])
  svg.append(f'<path d="M{a[0]},{a[1]} L{b[0]},{b[1]}" stroke="#73879D" stroke-width=".9" fill="none"/>');segments.append([a,b])
 def arrow(a,b):
  segment(a,b);angle=math.atan2(b[1]-a[1],b[0]-a[0])
  for sign in [-1,1]:segment((b[0]-4*math.cos(angle)+sign*2*math.sin(angle),b[1]-4*math.sin(angle)-sign*2*math.cos(angle)),b)
 def card(top,height,title,body,role='main',x=34,width=W-68,size=9.5):
  rect(x,top,width,height,role);text(title,x+11,top+8,11,True,PALETTE[role][1])
  used=para(body,x+11,top+27,width-22,size)
  assert 27+used<=height-5,(title,used,height)

 text('9TH CORE  /  PHASE 1  /  ĐỒNG BỘ NOTEBOOK BỘ 09',34,22,9,True,'#53718D')
 text('Dữ liệu và bộ thuật ngữ',34,39,21,True)
 text('Một sơ đồ đầy đủ: sáu mốc, 10 bước làm sạch và hai nhánh đầu ra.',34,70,10)
 for x,role,label in [(34,'main','Đầu vào / xử lý'),(225,'done','Đã bàn giao'),(410,'partial','Còn hoàn thiện')]:
  rect(x,94,8,8,role);text(label,x+14,90,8.7)
 card(116,62,'01. Khóa validation và test từ nguồn thật',
      'Kiểm nguồn, quyền/ghi công và không trùng; mỗi tập 4.000 cặp. Khóa danh sách mẫu trước khi sinh train, dùng chung cho hai hướng; không dùng test để chọn model.')
 arrow((W/2,178),(W/2,187))
 card(191,60,'02. Tiếp nhận raw train theo ba nhóm',
      'AI sinh 72.000 cặp EN–VI trong 1.907 file. Nhóm: general, it_communication, it_technical. Giữ nguyên raw; Python kiểm file, cấu trúc, số lượng và hash.')
 arrow((W/2,251),(W/2,260))
 rect(34,264,W-68,185,'main');text('03. Làm sạch và đối soát bằng Python',45,273,11,True,PALETTE['main'][1])
 text('Đọc cột trái 1–5, rồi cột phải 6–10; không dịch lại hoặc tự gán lại nhóm.',45,291,8.7)
 steps=[
  ('1. Tiếp nhận raw','Đúng nguồn, target và binding.'),
  ('2. Kiểm cấu trúc và nhóm','Đúng trường, kiểu, nhóm và số lượng.'),
  ('3. Thống kê trước làm sạch','Ghi tín hiệu; chưa tự coi là cặp loại.'),
  ('4. Loại lỗi cơ học rõ ràng','Rỗng, control lỗi, literal không an toàn.'),
  ('5. Chuẩn hóa và giữ kỹ thuật','NFC ngoài code/lệnh/path/placeholder.'),
  ('6. Loại cặp trùng tập đánh giá','So cả EN và VI với tập đã khóa.'),
  ('7. Loại cặp trùng train','Trong batch và train đã nhận.'),
  ('8. Loại URL/email trơ','Chỉ khi cả hai vế là địa chỉ trơ.'),
  ('9. Ghi clean và số lượng','Ghi nhất quán; replay không cộng lại.'),
  ('10. Thống kê sau và đối soát','Khớp số vào, loại, giữ theo nhóm.')]
 for i,(title,body) in enumerate(steps):
  x=45 if i<5 else 310;top=309+(i%5)*27
  text(title,x,top,9.1,True);used=para(body,x,top+12,236,8.3);assert used<=14
 arrow((W/2,449),(W/2,458))
 card(462,57,'04. Chốt train theo số thực tế',
      '72.000 raw → 71.791 clean; loại 209 cặp trùng train. Chỉ chốt khi dữ liệu không rỗng, không pending/stop và kiểm toàn vẹn đạt.',size=9.3)
 mid=528;segment((W/2,519),(W/2,mid))
 cw=(W-88)/2
 for x in [34,54+cw]:
  center=x+cw/2;segment((W/2,mid),(center,mid));arrow((center,mid),(center,532))
 rect(34,536,cw,177,'done');text('05. Xuất và kiểm ba tập',45,545,11,True,PALETTE['done'][1])
 para('Train: 71.791 cặp từ clean đã chốt.\nValidation: 4.000 cặp từ lock.\nTest: 4.000 cặp từ lock.\n\nGiữ đúng mẫu đã khóa, không chia lại.\nKiểm file/hash, số cặp và nguồn;\nID/cặp chuẩn hóa không trùng.\n\nBàn giao dataset cho Phase 2.',45,568,cw-22,9.1)
 x=54+cw;rect(x,536,cw,177,'partial');text('06. Xây glossary IT riêng',x+11,545,11,True,PALETTE['partial'][1])
 para('47.978 cặp clean IT → 240 batch.\nAI hỗ trợ tìm/định nghĩa EN–VI.\nPython kiểm cấu trúc, gộp trùng.\nBản sửa r02 giữ riêng lịch sử.\n\nv50/r02: 3.105 mục, 50/240 batch.\nCòn 190 batch; chưa duyệt hết nghĩa.\n\nChỉ tra trên câu B sau dịch;\nkhông đưa vào train hoặc sửa B.',x+11,568,cw-22,9.1)
 card(729,68,'Đọc đúng trạng thái và giới hạn',
      'Dataset đã bàn giao; glossary chưa hoàn tất và không chặn train teacher. Kiểm cơ học không thay duyệt nghĩa/bản dịch/nhóm toàn bộ. Phase 3 đã có matcher; UI/API/Phase 4 chưa triển khai. Mỗi cặp dữ liệu dùng cho hai hướng dịch.',role='note',size=9)
 text('Nguồn: WORKFLOW, STATUS, GLOSSARY; notebook ban_doc_20261209/phase01.',34,803,8)
 text('09/12/2026  |  A4 dọc  |  Sơ đồ giải thích kết quả đã có, không chạy lại dữ liệu.',34,817,8)
 pdf.showPage();pdf.save();svg.append('</svg>')
 (D/'so_do_phase01.svg').write_text('\n'.join(svg),encoding='utf-8')
 (D/'layout.json').write_text(json.dumps(dict(text=texts,segments=segments,boxes=boxes,steps=steps),ensure_ascii=False,indent=2),encoding='utf-8')
 print('Created one A4 diagram; 6 milestones, 10 cleaning steps, separate dataset/glossary branches.')

if __name__=='__main__':main()
