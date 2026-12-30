import tomllib,json,copy,subprocess,sys,os
# Everything is drawn into fig/ and out/ of the current folder. OPENMERC = a clone of github.com/dylanyaga/openMerc with Sprite Studio built.
OPENMERC=os.environ.get('OPENMERC','openMerc')
F=OPENMERC+'/Resources/Figures/'
P=OPENMERC+'/Source/SpriteStudio/build/linux/openmerc-sprite-studio'
base=tomllib.load(open(F+'mercenary.toml','rb'))
def piece(n): return copy.deepcopy(tomllib.load(open(F+'wardrobe/%s.toml'%n,'rb')))
def fig(name,wear,mats,shape=None,**k):
    f=copy.deepcopy(base); f['name']=name; f['worn']=[]; f.update(k)
    M={m[0]:m for m in f['materials'] if m[0] in('skin','eyes','linen')}
    for w in wear:
        p=w if isinstance(w,dict) else piece(w)
        for m in p['materials']: M[m[0]]=m
        f['worn']+=p['worn']
        if 'weapon' in p: f['weapon']=p['weapon']
    for n,v in mats.items():
        o=M.get(n) or [n,0,0,0,34,62,4,6]
        M[n]=[n]+list(v)+(o[4:] if len(v)==3 else [])
    f['materials']=list(M.values())
    if shape: f['shape']=shape
    out=[]
    for a,v in f.items():
        if a in('materials','parts','worn'): out.append(a+' = [\n'+''.join('  '+json.dumps(x)+',\n' for x in v)+']')
        else: out.append(a+' = '+json.dumps(v))
    fn='fig/%s.toml'%name.lower().replace(' ','_'); open(fn,'w').write('\n'.join(out)+'\n')
    d='out/'+name.lower().replace(' ','_')
    r=subprocess.run([P,'draw',fn,d,'--replace'],capture_output=True,text=True); print(name,(r.stdout+r.stderr).strip()[-300:])
def short_sleeves(p):
    p['worn'][0][2]=[["robe","Trunk","Chest","Belly","Shoulder blade","Seat","Upper arm"]]
    p['worn'][0][4]=[x for x in p['worn'][0][4] if x[0]!='Sleeve end']; return p
def sleeves(p,k):
    for x in p['worn'][0][4]:
        if x[0].startswith('Sleeve'): x[7:]=[[q[0]]+[round(v*k) for v in q[1:]] for q in x[7:]]
    return p
def mantle(mat,c):   # a cloth over the shoulders, open at the neck
    return dict(materials=[[mat]+list(c)+[30,62,5,8]],worn=[["shoulders","Mantle",[],[],[["Mantle","torso","middle",mat,10,[6,6],[0,0],
        [70,60,31,35],[82,56,31,34],[93,40,27,29],[101,27,20,24]]]]])
def stole(mat,c):    # a strip of cloth down the front
    return dict(materials=[[mat]+list(c)+[34,62,4,6]],worn=[["over","Stole",[],[],[
        ["Stole","torso","middle",mat,60,[0,0],[4,0],"plate",[0,13,27,0],[40,13,28,0],[70,14,31,0],[88,15,30,0]],
        ["Stole below","hips","middle",mat,60,[0,0],[0,0],"plate",[-104,13,43,0],[-60,13,38,0],[-20,13,34,0],[2,13,32,0]]]]])
def cowl_down():
    p=piece('hood'); p['worn'][0][3]=[]; p['worn'][0][4]=[p['worn'][0][4][1],
        ["Hood down","torso","middle","cloak",0,[8,8],[-26,0],[80,30,0,14],[92,32,0,18],[106,24,0,14]]]; return p
def tonsure(): 
    p=piece('short_hair'); p['worn'][0][4][0][7:]=[[18,23,0,25],[40,28,2,32],[58,29,8,32],[66,26,8,28]]; return p
if __name__=='__main__':
    fig('Fallen Monk',[sleeves(short_sleeves(piece('robe')),.86),'shoes',mantle('mantle',(140,40,28))],dict(robe=(206,122,34),belt=(120,34,26),boots=(92,62,40)))
    fig('Fallen Mystic',['robe','shoes','hood',stole('stole',(150,156,176))],dict(robe=(104,108,122),cloak=(80,84,98),belt=(54,56,68),boots=(60,58,62)))
    fig('Master Kesh',[sleeves(piece('robe'),.9),'shoes','bun','moustache',stole('stole',(178,28,28)),mantle('mantle',(120,22,24))],dict(robe=(50,46,54),belt=(198,150,52),boots=(40,34,34),hair=(34,28,28)),shape=[["Shoulders",110]])
    fig('Fallen Abbot',['robe','shoes','long_beard',tonsure(),mantle('mantle',(204,156,48)),stole('stole',(204,156,48))],dict(robe=(216,208,188),belt=(150,108,40),boots=(150,112,50),hair=(222,220,214)),shape=[["Belly",125]])
    fig('Brother Anselm',[sleeves(piece('robe'),.95),'shoes',cowl_down(),'short_beard',tonsure()],dict(robe=(172,146,110),cloak=(134,104,72),belt=(236,226,200),boots=(96,68,44),hair=(128,112,96)),shape=[["Belly",125]])
