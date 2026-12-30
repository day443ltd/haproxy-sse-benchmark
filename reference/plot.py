"""Make the shareable graphic from the CSV files in results/. Requires matplotlib."""
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
import csv
from decimal import Decimal,ROUND_HALF_UP
from pathlib import Path
root=Path(__file__).resolve().parent
def load(name):
    with (root/'results'/name).open() as f: return list(csv.DictReader(f))
def ms(x):return str(Decimal(x).quantize(Decimal(1),rounding=ROUND_HALF_UP))
events=load('events.csv')
summary=load('summary.csv')
bg='#FAF8F2'; ink='#132E40'; mute='#425B68'; red='#B53127'; teal='#006F68'; grid='#D7DDD9'
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':12})
fig=plt.figure(figsize=(10,11.4),dpi=160,facecolor=bg)
def txt(x,y,s,size,colour=ink,w='normal',**kw):
    fig.text(x,y,s,fontsize=size,color=colour,fontweight=w,va='center',**kw)
txt(.064,.95,'HAPROXY     /     SERVER-SENT EVENTS',12,teal,'bold')
txt(.062,.895,'Three events at once',33,ink,'bold')
txt(.064,.848,'A Python loop sent one event every 100 ms. Here’s when the client read them.',13.2)
txt(.064,.787,'HAProxy 3.4.6    /    First run',16,ink,'bold')
txt(.064,.743,'Without the flag',12.4,red,'bold')
txt(.303,.743,'With option http-no-delay',12.4,teal,'bold')
ax=fig.add_axes([.122,.535,.795,.17],facecolor=bg)
for name,c in [('3.4.6',red),('3.4.6-flag',teal)]:
    e=[row for row in events if row['arm']==name and row['trial']=='1' and int(row['event'])<=8]
    x=[float(i['elapsed_ms']) for i in e]
    y=[int(i['event']) for i in e]
    ax.plot(x,y,'o-',color=c,lw=2.0,ms=8.2,markeredgewidth=.9,markeredgecolor=bg,zorder=4 if c==red else 3)
ax.set_xlim(0,960); ax.set_ylim(.45,8.7)
ax.set_xticks([0,100,200,300,400,500,600,700,800,900])
ax.set_yticks(list(range(1,9)))
ax.tick_params(length=0,pad=6,labelcolor=mute,labelsize=10.5)
ax.grid(axis='x',color=grid,lw=.8)
ax.set_ylabel('Event number',fontsize=11.5,labelpad=10,color=mute)
ax.set_xlabel('Time since request (ms)',fontsize=11.5,labelpad=7,color=mute)
for s in ax.spines.values():s.set_visible(False)
ax.text(540,3.7,'514.0 ms',color=red,fontsize=11.4,fontweight='bold',va='center',bbox=dict(facecolor=bg,edgecolor='none',pad=1))
ax.text(837,6.6,'813.8 ms',color=red,fontsize=11.4,fontweight='bold',va='center',bbox=dict(facecolor=bg,edgecolor='none',pad=1))
txt(.064,.45,'Longest pause between events',16,ink,'bold')
txt(.064,.413,'Median of 10 runs per route. Each stream contained 21 events.',12.5,mute)
ax=fig.add_axes([.372,.151,.526,.231],facecolor=bg)
labels=['Direct to source','3.4.6','3.4.6  +  flag','3.4.11','3.4.11  +  flag','3.5.2']
for i,item in enumerate(summary):
    n=float(item['python_median_max_gap_ms'])
    col=red if i==1 else (mute if i==0 else teal)
    ax.barh(5-i,n,height=.48,color=col,zorder=2)
    ax.text(n+6,5-i,ms(item['python_median_max_gap_ms'])+' ms',va='center',fontsize=12.6,color=col,fontweight='bold')
    ax.text(-12,5-i,labels[i],va='center',ha='right',fontsize=12.7,color=ink,fontweight='bold' if i==1 else 'normal')
ax.set_xlim(0,366); ax.set_ylim(-.5,5.5)
ax.set_xticks([0,100,200,300]);ax.set_yticks([])
ax.tick_params(length=0,pad=6,labelcolor=mute,labelsize=10)
ax.grid(axis='x',color=grid,lw=.85)
for s in ax.spines.values():s.set_visible(False)
txt(.064,.087,'Flag = option http-no-delay. All routes used plain HTTP/1.1 on Linux loopback.',11.5,mute)
txt(.064,.056,'Synthetic SSE data. Client read times rounded to 0.1 ms. No model or GPU was involved.',11.1,mute)
fig.savefig(root/'HAProxy-SSE-Results.png',facecolor=bg)
