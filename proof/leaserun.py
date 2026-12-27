from pathlib import Path
import subprocess,sys
D=Path(__file__).resolve().parent
if __name__=='__main__':
    jobs=[subprocess.Popen([sys.executable,'-B',str(D/'leasebench.py'),*a]) for a in [['Cache']]+[['MultinomialNB',str(i)] for i in range(4)]]
    assert [j.wait() for j in jobs]==[0]*len(jobs)
    for label in ('MultinomialNB.csv','MultinomialNB_idx.csv'):
        with (D/('lease_'+label)).open('wb') as f:
            for i in range(4):
                p=D/('lease_'+str(i)+'_'+label)
                lines=p.read_bytes().splitlines(keepends=True)
                f.writelines(lines if i==0 else lines[1:])
