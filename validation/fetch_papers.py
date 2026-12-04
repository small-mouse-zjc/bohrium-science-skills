import json, re, subprocess, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
NS={'a':'http://www.w3.org/2005/Atom'}
queries=[
 ("R1","biology","EGFR signaling pathway"),
 ("R1","materials","perovskite solar cell stability"),
 ("R1","geoscience","shale pore structure gas"),
 ("R2","neuroscience","synaptic plasticity hippocampus"),
 ("R2","catalysis","CO2 hydrogenation catalyst selectivity"),
 ("R2","hydrology","groundwater recharge isotope"),
 ("R3","immunology","CAR-T cell exhaustion"),
 ("R3","energy","lithium-ion battery degradation"),
 ("R3","geophysics","earthquake rupture directivity"),
]
out=[]
for rnd,dom,q in queries:
    url="https://export.arxiv.org/api/query?search_query="+urllib.parse.quote("all:"+q)+"&max_results=5"
    try:
        xml=urllib.request.urlopen(url,timeout=40).read()
        root=ET.fromstring(xml)
        entries=root.findall('a:entry',NS)
    except Exception as e:
        print("FAIL",q,e); continue
    pick=None
    for e in entries:
        title=" ".join(e.find('a:title',NS).text.split())
        links=[l.get('href') for l in e.findall('a:link',NS)]
        pdf=next((l for l in links if '/pdf/' in l),None)
        if pdf: pick=(title,pdf.replace('http://','https://')); break
    if not pick:
        print("NOPDF",q); continue
    title,pdf=pick
    fn=re.sub(r'[^A-Za-z0-9]+','_',q)[:40]+".pdf"
    dest=Path('papers')/fn
    if not dest.exists():
        subprocess.run(["curl","-sSL","-o",str(dest),pdf],timeout=90)
    out.append({"round":rnd,"domain":dom,"query":q,"title":title,"pdf_url":pdf,
                "path":str(dest),"bytes":dest.stat().st_size if dest.exists() else 0})
    print(rnd,dom,dest.stat().st_size,title[:80])
json.dump(out,open('papers.json','w'),indent=2,ensure_ascii=False)
