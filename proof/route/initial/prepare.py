"""Rebuild the portable payload in a scratch directory. Never include private inputs."""
from pathlib import Path
import json,sys,hashlib,zipfile,gzip,os,ast,re,collections,base64,random,textwrap,shutil
from collections import Counter
D=Path(__file__).resolve().parent
def build(db,mnist,root,out):
    import networkx as nx
    out.mkdir(exist_ok=True,parents=True)
    a=json.loads(db.read_text('utf8'));jobs=json.loads((D.parent.parent.parent/'traceplan/selected.json').read_text())
    code='from __future__ import annotations\nimport enum, re, collections\n'
    for n,i in [('Retry',1483),('Specifier',497),('Choice',150)]:
        r=a[i];assert jobs[str(i)]['sha']==r['sha']
        for j,parts in enumerate(r['sources']):
            code+='\nclass '+n+str(j)+':\n'
            for name,src in parts.items():
                tree=ast.parse(src).body[0];assert tree.name==name
                code+=textwrap.indent(src,'    ')+'\n'
    river=(root/'river-0.22.0/river/naive_bayes/multinomial.py').read_text('utf8')
    t=next(q for q in ast.parse(river).body if isinstance(q,ast.ClassDef) and q.name=='MultinomialNB')
    code+='\nclass NB:\n'
    for q in t.body:
        if isinstance(q,ast.FunctionDef) and q.name in ('__init__','learn_one'):code+=textwrap.indent(ast.unparse(q),'    ')+'\n'
    (out/'cases.py').write_text(code,'utf8')
    z=mnist.read_bytes();assert hashlib.sha256(z).hexdigest()=='a7d6d6a6e8284ff5ea34b9ed04bff6b7f07dd2bb39f504c01ee251d12c70232a'
    with gzip.open(mnist) as f:images=f.read(16+784*40)[16:]
    (out/'images.dat').write_bytes(images)
    messages=zipfile.ZipFile(root/'sms.zip').read('SMSSpamCollection').decode().splitlines()
    # No text or phone numbers in the deployment payload.
    rows=[];idx={}
    for msg in messages[:512]:
        label,s=msg.split('\t',1);tokens=re.findall('[a-z]+',s.lower())
        if tokens:rows.append([list(Counter(idx.setdefault(t,len(idx)) for t in tokens).items()),int(label=='spam')])
    (out/'jobs.json').write_text(json.dumps(dict(rows=rows,graph=[list(q) for q in nx.karate_club_graph().adj.values()])))
    for name in ['runner.py','requirements.txt']:shutil.copyfile(D/name,out/name)
    shutil.copyfile(D.parent.parent.parent/'traceplan/link_proof.py',out/'link.py')
    (out/'manifest.json').write_text(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file() and p.name in ['runner.py','link.py','cases.py','requirements.txt','images.dat','jobs.json']},sort_keys=True,indent=1))
if __name__=='__main__':build(Path(sys.argv[1]),Path(sys.argv[2]),Path(os.environ['SAF_VENDOR']),Path(sys.argv[3]))
