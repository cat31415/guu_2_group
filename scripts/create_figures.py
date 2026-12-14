"""Generate the data-model figure; the text model is in docs/architecture.md."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import math
ROOT=Path(__file__).resolve().parent.parent
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
font=lambda size:ImageFont.truetype(FONT,size)
im=Image.new('RGB',(1440,840),'white');d=ImageDraw.Draw(im)
def box(x,y,w,h,title,body):
    d.rounded_rectangle((x,y,x+w,y+h),12,fill='#f5f7f1',outline='#728571',width=2)
    d.text((x+18,y+15),title,font=font(26),fill='#193e36')
    d.line((x+15,y+53,x+w-15,y+53),fill='#c5d0c0',width=1)
    d.multiline_text((x+18,y+67),body,font=font(20),fill='#455946',spacing=9)
def arrow(points,label=None,where=None):
    d.line(points,fill='#718b75',width=3)
    x,y=points[-1];xx,yy=points[-2];a=math.atan2(y-yy,x-xx)
    d.polygon([(x,y),(x-14*math.cos(a-.5),y-14*math.sin(a-.5)),(x-14*math.cos(a+.5),y-14*math.sin(a+.5))],fill='#718b75')
    if label:d.text(where,label,font=font(18),fill='#607b65')
box(35,55,370,180,'Property','Адрес, тип, координаты\nПлощадь, цена, статус\nagent_id')
box(535,55,370,180,'Client','Имя, контакты, запрос\nБюджет, статус\nagent_id')
box(1035,55,370,180,'User','Пользователь\nГруппы и разрешения')
box(25,465,320,190,'PropertyPhoto','property_id\nФайл и подпись')
box(382,465,320,190,'Appointment','property_id, client_id\nagent_id, вид, статус\nНачало и окончание')
box(740,465,320,190,'Deal','property_id, client_id\nagent_id, сумма, дата\nСтавка и комиссия')
box(1095,465,320,190,'Interaction','client_id, author_id\nВид и время\nСодержание')
arrow([(185,235),(185,465)],'1 : N',(205,335))
arrow([(350,235),(470,465)],'1 : N',(350,330))
arrow([(620,235),(570,465)],'1 : N',(623,330))
arrow([(405,180),(450,180),(450,390),(820,390),(820,465)],'1 : N',(755,360))
arrow([(850,235),(940,465)],'1 : N',(908,305))
arrow([(905,180),(1255,465)],'1 : N',(1120,330))
d.text((35,715),'User связан с объектом, клиентом, событием и сделкой как ответственный.',font=font(22),fill='#405944')
d.text((35,755),'User также является автором взаимодействия. Эти линии опущены для читаемости.',font=font(22),fill='#405944')
d.text((35,795),'AgencySettings хранит начальную ставку. Ставка каждой сделки сохраняется отдельно.',font=font(22),fill='#405944')
(ROOT/'output/figures').mkdir(exist_ok=True,parents=True);im.save(ROOT/'output/figures/erd.png')
