"""Draws every creature look of Dec 29, 2026 from scratch, in the right order, into out/ of the current folder.

    OPENMERC=<openMerc clone with Sprite Studio built> python3 draw_all.py
    python3 release_art.py <client-dist clone>         puts the pictures there under their numbers and renews the manifest
"""
import glob,os,shutil,subprocess,sys,time
D=os.path.dirname(os.path.abspath(__file__))
for d in('fig/poses','out','new'): os.makedirs(d,exist_ok=True)
env=dict(os.environ,OPENMERC=os.path.abspath(os.environ.get('OPENMERC','openMerc')))
for f in glob.glob(env['OPENMERC']+'/Resources/Figures/poses/*.toml'): shutil.copy(f,'fig/poses/')      # the tool's own moves
for s in('make','forge','drowned','hag','bog','maud','water','ashra','brood','firelord','attacks','quarry','sailor_head','bog_head'):
    t=time.time(); r=subprocess.run([sys.executable,D+'/'+s+'.py'],env=env,capture_output=True,text=True); print('%-12s %3d s %s'%(s,time.time()-t,'ok' if not r.returncode else 'FAILED')); 
    if r.returncode: print(r.stderr[-900:]); sys.exit(1)
