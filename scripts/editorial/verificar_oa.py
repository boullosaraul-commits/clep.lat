#!/usr/bin/env python3
"""Verifica acceso público y separa acceso vivo de evidencia OA.

La fuente puede acreditar OA, pero la elegibilidad exige además que el enlace
concreto responda. Las verificaciones HTTP son concurrentes y acotadas para que
un backlog grande no bloquee el job diario.
"""
import csv,json,os,sys,urllib.request,urllib.parse,re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[2]
P=Path(os.getenv("CLEP_CANDIDATES_PATH",str(ROOT/"data/editorial/candidatos.csv"))).resolve()
sys.path.insert(0,str(ROOT/"scripts/editorial"))
from calcular_prioridad_editorial import (editorial_value,freshness,pertinence_component,
    pluralism_value,recency_from_days,regional_value,norm,reference_now,thematic_approved)
PRIORITY_CFG=ROOT/"data/editorial/prioridad_editorial.json"
UA="CLEP-editorial/3.0 (+https://clep.lat)"
LEGIT_SOURCE_TYPES={"nep_report","doab_rest","doab_oai"}
LEGIT_SOURCE_IDS={"doab-economics"}
ACADEMIC={"paper","book","chapter","report","policy_brief","special_issue","thesis","edition_translation"}

def verify_public_url(url,pdf_required=False):
    if not url or urlparse(url).scheme!="https":return False,"",""
    timeout=float(os.getenv("OA_HTTP_TIMEOUT","12"))
    for method in ("HEAD","GET"):
        try:
            headers={"User-Agent":UA,"Accept":"text/html,application/pdf,*/*;q=0.5"}
            if method=="GET":headers["Range"]="bytes=0-2047"
            req=urllib.request.Request(url,headers=headers,method=method)
            with urllib.request.urlopen(req,timeout=timeout) as r:
                final=r.geturl();ct=(r.headers.get("Content-Type") or "").lower()
                if urlparse(final).scheme!="https":continue
                if pdf_required:
                    ok=("application/pdf" in ct or urlparse(final).path.lower().endswith(".pdf"))
                else:
                    ok=(200<=getattr(r,"status",200)<400)
                if ok:return True,final,ct
        except Exception:pass
    return False,"",""

def needs_check(r):
    kind=r.get("content_type") or ""
    if kind and kind not in ACADEMIC:return None
    if not r.get("title"):return None
    if r.get("access_status") in {"PUBLIC_ACCESS_VERIFIED","VERIFICADO"}:return None
    url=(r.get("access_url") or "").strip()
    if not url:return None
    if kind in {"paper","book","chapter","thesis","edition_translation"} and not r.get("authors"):return None
    pdf_required=False
    if r.get("source_type")=="crossref_academic":
        if not (url.lower().endswith(".pdf") or "pdf" in url.lower()):return None
        pdf_required=True
    return url,pdf_required


def preverification_score(r,cfg,now):
    """Potencial editorial antes de O: P+V+A+R+H.

    No sustituye el índice final y nunca hace elegible un enlace no verificado;
    sólo decide qué URL comprobar primero dentro del cupo diario.
    """
    text=norm(" ".join([r.get("title",""),r.get("summary",""),r.get("notes",""),
                        r.get("venue",""),r.get("source_name","")]))
    p,_=pertinence_component(r,cfg)
    v=editorial_value(r,cfg,text)
    d,_=freshness(r,cfg,now)
    a=recency_from_days(d)
    reg=regional_value(r,cfg,text)
    h,*_=pluralism_value(r,cfg,text)
    return round(p+v+a+reg+h,1)

def legitimate_oa(r):
    explicit_open_license="open_license_url=" in (r.get("notes") or "")
    return (r.get("source_type") in LEGIT_SOURCE_TYPES
            or r.get("source_id") in LEGIT_SOURCE_IDS
            or (r.get("source_type")=="crossref_academic" and explicit_open_license)
            or (r.get("source_type")=="academic_oai" and r.get("oa_status")=="VERIFICADO_FUENTE"))

def oai_oa_evidence(xml, row):
    """Accept explicit rights only on the exact OAI record, never a HTTP 200."""
    ns={"oai":"http://www.openarchives.org/OAI/2.0/","dc":"http://purl.org/dc/elements/1.1/"}
    root=ET.fromstring(xml)
    record=root.find(".//oai:GetRecord/oai:record",ns)
    if record is None:return ""
    header=record.find("oai:header",ns)
    if header is None or header.get("status")=="deleted":return ""
    if (header.findtext("oai:identifier",default="",namespaces=ns) or "").strip()!=row.get("source_item_id"):return ""
    titles=[norm(x.text) for x in record.findall(".//dc:title",ns)]
    if norm(row.get("title")) not in titles:return ""
    rights=" ".join((x.text or "") for x in record.findall(".//dc:rights",ns))
    if re.search(r"https?://creativecommons\\.org/(?:licenses|publicdomain)/",rights,re.I):
        return "Licencia Creative Commons declarada en registro OAI exacto"
    if re.search(r"(?<!\\w)(?:open access|acceso abierto)(?!\\w)",rights,re.I) and not re.search(r"\\b(?:not|non|no|closed|restricted|embargo|restringido)\\b",rights,re.I):
        return "Acceso abierto explícito en registro OAI exacto"
    return ""

def recheck_oai_rights(row, sources):
    source=sources.get(row.get("source_id"),{})
    endpoint=source.get("url","")
    if not endpoint.startswith("https://") or not row.get("source_item_id"):return ""
    query=urllib.parse.urlencode({"verb":"GetRecord","metadataPrefix":"oai_dc","identifier":row["source_item_id"]})
    try:
        req=urllib.request.Request(endpoint+("&" if "?" in endpoint else "?")+query,headers={"User-Agent":UA})
        with urllib.request.urlopen(req,timeout=float(os.getenv("OA_HTTP_TIMEOUT","12"))) as response:
            return oai_oa_evidence(response.read(1_000_000),row)
    except Exception:return ""

def pending_rights(r,cfg,now):
    d,_=freshness(r,cfg,now)
    return (r.get("source_type")=="academic_oai"
            and r.get("access_status") in {"PUBLIC_ACCESS_VERIFIED","VERIFICADO"}
            and r.get("oa_status") not in {"VERIFICADO","VERIFICADO_FUENTE","OA_VERIFICADO"}
            and thematic_approved(r)[0] and d is not None and 0<=d<=cfg["eligibility"]["max_age_days"]
            and preverification_score(r,cfg,now)>=6)

def add_note(r,msg):
    notes=r.get("notes") or ""
    if msg not in notes:r["notes"]=(notes+" | "+msg).strip(" |")

def main():
    with P.open(encoding="utf-8",newline="") as f:
        rd=csv.DictReader(f);rows=list(rd);fields=rd.fieldnames
    limit=int(os.getenv("OA_VERIFY_LIMIT","80"));workers=max(1,min(int(os.getenv("OA_VERIFY_WORKERS","8")),16))
    cfg=json.loads(PRIORITY_CFG.read_text(encoding="utf-8"));now=reference_now()
    jobs=[]
    for i,r in enumerate(rows):
        spec=needs_check(r)
        if spec:jobs.append((i,*spec,preverification_score(r,cfg,now)))
    jobs.sort(key=lambda x:(-x[3], rows[x[0]].get("candidate_id") or ""))
    selected=jobs[:limit]
    access_yes=oa_yes=failed=0

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs={ex.submit(verify_public_url,url,pdf):i for i,url,pdf,_ in selected}
        for fut in as_completed(futs):
            i=futs[fut];r=rows[i]
            try:ok,final,_=fut.result()
            except Exception:ok,final=False,""
            if not ok:
                failed+=1
                if r.get("oa_status") in {"VERIFICADO_FUENTE","OA_VERIFICADO"}:
                    r["access_status"]="ACCESS_FAILED"
                    if r.get("status")=="OA_VERIFICADO":r["status"]="METADATOS_OBTENIDOS"
                continue
            r["access_url"]=final;r["access_status"]="PUBLIC_ACCESS_VERIFIED";r["rights_status"]="LINK_ONLY";access_yes+=1
            if legitimate_oa(r):
                r["oa_status"]="VERIFICADO_FUENTE";r["status"]="OA_VERIFICADO";oa_yes+=1
                add_note(r,"Acceso público verificado; OA respaldado por procedencia/licencia; derechos de reproducción no inferidos.")
            else:
                add_note(r,"Acceso público verificado; OA/licencia no inferidos automáticamente.")

    # Filas ya verificadas por HTTP y con evidencia OA conservan el estado fuerte.
    for r in rows:
        if r.get("access_status") in {"PUBLIC_ACCESS_VERIFIED","VERIFICADO"} and legitimate_oa(r):
            if r.get("oa_status") in {"VERIFICADO","VERIFICADO_FUENTE","OA_VERIFICADO"}:
                r["oa_status"]="VERIFICADO_FUENTE";r["status"]="OA_VERIFICADO"

    # Separate bounded lane for verified URLs with missing OA evidence.
    sources={s["id"]:s for s in json.loads((ROOT/"data/editorial/fuentes.json").read_text(encoding="utf-8"))["fuentes"]}
    pending=[r for r in rows if pending_rights(r,cfg,now)]
    pending.sort(key=lambda r:(-preverification_score(r,cfg,now),r.get("candidate_id","")))
    rights_limit=max(0,min(80,int(os.getenv("OA_RIGHTS_RECHECK_LIMIT","20"))))
    rights_yes=0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures={ex.submit(recheck_oai_rights,r,sources):r for r in pending[:rights_limit]}
        for fut in as_completed(futures):
            r=futures[fut];evidence=fut.result()
            if not evidence:continue
            ok,final,_=verify_public_url(r["access_url"])
            if not ok:continue
            r["access_url"]=final
            r["oa_status"]="VERIFICADO_FUENTE";r["status"]="OA_VERIFICADO"
            add_note(r,evidence+"; derechos de reproducción no inferidos.")
            rights_yes+=1
    print(f"Reverificación independiente OA: pendientes={len(pending)}; acreditados={rights_yes}")

    with P.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    scores=[x[3] for x in selected]
    rng=(f"{min(scores):.1f}-{max(scores):.1f}" if scores else "n/a")
    print(f"Verificación acceso priorizada P+V+A+R+H: candidatos={len(jobs)}; intentados={len(selected)}; potencial={rng}; vivos={access_yes}; fallidos={failed}; OA+acceso={oa_yes}; pendientes={max(0,len(jobs)-len(selected))}")

if __name__=="__main__":main()
