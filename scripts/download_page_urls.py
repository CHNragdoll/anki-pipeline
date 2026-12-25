"""Validate only canonical public page dimensions; never trust arbitrary URLs."""
import re
PATH=re.compile(r"/(?:|(?:math|politics|english|cs408|management199|economics396|answer-sheets|workbooks)/|(?:catalog|resources)/[A-Za-z0-9][A-Za-z0-9._-]{0,120}/)")
ORIGINS={"website":"https://kaoyan.dad.ac.cn","legacy":"https://chnragdoll.github.io/anki-pipeline"}
README="https://github.com/CHNragdoll/anki-pipeline"
def validate_event_pages(event):
    if "pages" not in event:return
    pages=event["pages"]
    if not isinstance(pages,list) or len(pages)>2000:raise ValueError("invalid page attribution")
    source=event["source"];seen=set();total=0
    for p in pages:
        if not isinstance(p,dict) or set(p)!={"url","evidence","requests"} or type(p["requests"]) is not int or p["requests"]<=0:raise ValueError("invalid page attribution row")
        url,evidence=p["url"],p["evidence"]
        if not isinstance(url,str) or not isinstance(evidence,str):raise ValueError("invalid page attribution type")
        if source=="readme":valid=url==README and evidence=="readme-entry"
        else:
            origin=ORIGINS.get(source, "")
            valid=bool(origin and url.startswith(origin) and PATH.fullmatch(url[len(origin):]) and evidence in {"tagged","matching-referrer"} and not (url==origin+"/" and evidence=="matching-referrer"))
        key=url,evidence
        if not valid or key in seen:raise ValueError("invalid or duplicate page attribution")
        seen.add(key);total+=p["requests"]
    if total>event["requests"]:raise ValueError("page counts exceed timed parent")
