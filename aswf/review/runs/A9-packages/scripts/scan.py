import sys, os, re
sys.stdout.reconfigure(encoding='utf-8')
pat = re.compile(rb'([A-Za-z]:\\\\?[^\x00-\x1f"<>|]{3,120})|(/home/[^\x00\s]{1,60})|(/Users/[^\x00\s]{1,60})|(BqMoni[^\x00\s]{0,60})|(-----BEGIN)|(AKIA[0-9A-Z]{16})|(ghp_[0-9A-Za-z]{20,})|(@[a-z0-9-]+\.(com|ru|org))|(password|secret|token)', re.I)
pat16 = re.compile(('[A-Za-z]:\\\\[\x20-\x7e]{3,100}').encode('utf-16-le'))
root = sys.argv[1]; n=0; hits=0
for dp, dn, fn in os.walk(root):
    for f in fn:
        p = os.path.join(dp, f); b = open(p,'rb').read(); n+=1
        for m in pat.finditer(b):
            hits+=1; print(os.path.relpath(p, root), hex(m.start()), m.group(0)[:140])
        for m in pat16.finditer(b):
            hits+=1; print(os.path.relpath(p, root), hex(m.start()), 'UTF16', m.group(0).decode('utf-16-le')[:120])
print('files', n, 'hits', hits)
