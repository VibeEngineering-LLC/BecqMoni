import sys, zipfile, hashlib, os
sys.stdout.reconfigure(encoding='utf-8')
src, out = sys.argv[1], sys.argv[2]
for rel in ['android/aswf-7.0.0.aar','csharp/Aswf.7.0.0.nupkg','java/aswf-7.0.0.jar','python/aswf-7.0.0-py3-none-any.whl']:
    p = os.path.join(src, rel)
    z = zipfile.ZipFile(p)
    dst = os.path.join(out, os.path.basename(rel))
    print('==', rel, len(z.infolist()), 'entries')
    for i in z.infolist():
        print('  %8d %s %s' % (i.file_size, '%04d-%02d-%02d %02d:%02d' % i.date_time[:5], i.filename))
        n = os.path.normpath(i.filename)
        if n.startswith('..') or os.path.isabs(n): print('   !! unsafe path'); continue
    z.extractall(dst)
    # nested zips
    for i in z.infolist():
        if i.filename.endswith(('.jar','.zip')):
            zz = zipfile.ZipFile(os.path.join(dst, i.filename))
            print('   nested', i.filename, [x.filename for x in zz.infolist()][:200])
            zz.extractall(os.path.join(dst, i.filename + '_x'))
