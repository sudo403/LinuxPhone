"""Generate the three original Nura backgrounds offline, without external assets."""
import math,sys
from pathlib import Path
from PIL import Image, ImageDraw
folder=Path(sys.argv[1])
for i,(top,bottom,light,waves) in enumerate([
 ('#081835','#186572','#ffe7a9',['#499495','#296b82','#174660','#0b2438']),
 ('#321c52','#fc9269','#fff2c9',['#cf6868','#8e445d','#532955','#291c43']),
 ('#131331','#5d55bd','#b9faff',['#575dea','#4040af','#292779','#181a46'])]):
 im=Image.new('RGB',(1080,2400))
 pen=ImageDraw.Draw(im)
 def rgb(c):return bytes.fromhex(c[1:])
 for y in range(2400):
  pen.line((0,y,1079,y),fill=tuple(round(a+(b-a)*min(1,y/1500)) for a,b in zip(rgb(top),rgb(bottom))))
 x=720-150*i
 pen.ellipse((x-170,810,x+170,1150),fill=light)
 for j,color in enumerate(waves):
  pen.polygon([(0,2400)]+[(u,round(1140+j*186+120*math.sin(u/317+j*1.8+i)+30*math.sin(u/119+i))) for u in range(1080)]+[(1079,2400)],fill=color)
 # Nura monogram
 pen.line([(485,2000),(485,1895),(595,2000),(595,1895)],fill=light,width=12,joint='curve')
 im.save(folder/f'nura-{i}.png',compress_level=6)
