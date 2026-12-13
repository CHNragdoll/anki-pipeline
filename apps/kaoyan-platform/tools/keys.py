"""Refresh grading from an unchanged PG snapshot without rewriting paths."""
from drill import *
for path in Path(sys.argv[1]).glob('*.json'):
    if path.stem=='math3-exams':continue
    target=out/(path.name.split('-')[0]+'.json')
    records=json.loads(target.read_text())
    source=[x for x in json.loads(path.read_text())[0] if '大纲' not in x['Title']]
    for item,x in zip(records,source,strict=True):
        assert item['title']==x['Title']
        if '选' not in x['Title']: continue
        options,key=grading(x)
        if key and set(key)<=set(options):
            item.update(options=options,key=''.join(sorted(key)),multi='多选' in x['Title'] or len(key)>1)
    print(target,sum(bool(r['key']) for r in records))
    target.write_text(json.dumps(records,ensure_ascii=False))
