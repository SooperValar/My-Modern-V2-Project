"""Every approved look, from Sprite Studio's drawings into a client-dist clone, with the manifest."""
import os,sys,glob,hashlib,re
S=lambda n:65536+448*(n-40900)
MAP={64000:'fallen_monk',64500:'fallen_mystic',65000:'master_kesh',45000:'fallen_abbot',45500:'brother_anselm',55000:'iron_golem',56000:'forgemaster',57000:'brass_colossus_big',50000:'drowned_sailor',50500:'bog_man',52000:'barrow_wight',53000:'broodmother',54000:'lizard_hatchling',58000:'sea_hag',41000:'quarry_golem_pick',
 S(40900):'iron_golem_hammer',S(40901):'iron_golem_unfinished',S(40902):'barrow_king_ulfgar',S(40903):'drowned_deckhand',S(40904):'captain_morrow',S(40905):'barrow_wight_hooded',S(40906):'barrow_wight_scribe',S(40907):'maud_b',S(40908):'bog_man_antlered',S(40909):'water_spirit_w',S(40910):'water_sentinel_w',S(40911):'ashra_w',S(40912):'fire_lord_w',S(40913):'quarry_golem_sledge',S(40914):'prime_golem'}
if __name__=='__main__':
    dist=sys.argv[1]; out='out'; put={}
    for b,n in MAP.items():
        fs=glob.glob('%s/%s/*.png'%(out,n)); assert len(fs) in(392,448),(n,len(fs))
        for f in fs: put['GFX/%05d.png'%(b+int(os.path.basename(f)[:-4]))]=open(f,'rb').read()
    for i in(44524,44525): put['GFX/%d.png'%i]=open('%s/%d.png'%(out,i),'rb').read()
    lines=open(dist+'/manifest.txt',newline='').read().split('\n'); at={l.split(' ',3)[3].strip():i for i,l in enumerate(lines) if l.startswith('file ')}
    eol='\r' if lines[0].endswith('\r') else ''; new=changed=same=0; add=[]
    for p,d in sorted(put.items()):
        q=dist+'/'+p; old=open(q,'rb').read() if os.path.exists(q) else None
        if old==d: same+=1
        else: open(q,'wb').write(d); new+=old is None; changed+=old is not None
        l='file %s %d %s%s'%(hashlib.sha256(d).hexdigest(),len(d),p,eol)
        if p in at: lines[at[p]]=l
        else: add.append((p,l))
    last=max(i for p,i in at.items() if p.startswith('GFX/')); lines[last+1:last+1]=[l for _,l in add]
    open(dist+'/manifest.txt','w',newline='').write('\n'.join(lines)); print('new',new,'changed',changed,'same',same)
    # check the whole folder against the manifest
    bad=0; seen=set()
    for l in lines:
        if not l.startswith('file '): continue
        _,h,s,p=l.strip().split(' ',3); seen.add(p); d=open(dist+'/'+p,'rb').read()
        if hashlib.sha256(d).hexdigest()!=h or len(d)!=int(s): bad+=1; print('BAD',p)
    g={'GFX/'+f for f in os.listdir(dist+'/GFX')}; print('manifest files',len(seen),'bad',bad,'not listed',len(g-seen),'missing',len([p for p in seen if p.startswith('GFX/') and p not in g]))
