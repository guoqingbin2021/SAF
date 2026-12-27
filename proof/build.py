from pathlib import Path
import os,sys
from setuptools import setup,Extension
os.chdir(Path(__file__).resolve().parent)
assert sys.version_info[:2]==(3,12)
setup(name='checkplan',version='1.0',ext_modules=[Extension('checkplan',['guard.c'])],script_args=['build_ext','--inplace'])
