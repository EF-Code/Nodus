"""Fresh-process peak RSS control (Linux), for the actual NLUS PDF."""
import json
import subprocess
import sys
from pathlib import Path

def main():
    cases=['NLUS-Francis-v2.pdf']
    rows=[]
    for name in cases:
        for slots in (0,1,2):
            for stream in (False,True):
                proc=subprocess.run([sys.executable,__file__,'--worker',name,str(slots),str(int(stream))],check=True,capture_output=True,text=True)
                rows.append(json.loads(proc.stdout))
    Path('memory_results.json').write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':
    if len(sys.argv)>1:
        import resource,hashlib,structured
        name,slots,stream=sys.argv[2:];data=(Path('media')/name).read_bytes()
        a,r,_=structured.search(data,int(slots),bool(int(stream)),True,max_stage=20)
        print(json.dumps({'name':name,'slots':int(slots),'stream':bool(int(stream)),'archive_hash':hashlib.sha256(a).hexdigest(),'archive':len(a),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'seconds':r['seconds']}))
    else:main()
