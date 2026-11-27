"""Junta os meses processados (work/sia) com o cadastro (work/cnes.json.gz) e grava um arquivo por município e ano:
dados/estab/<ANO>/<IBGE6>.json = {"ano", "meses": ["AAAAMM", ...], "e": {cnes: {"n": nome, "t": tipo, "j": natureza, "p": {proc: [qtd por mês]}, "v": valor aprovado no ano}}}
e o índice dados/estab/indice.json."""
import glob, json, os, re, time
from collections import defaultdict
from comum import gz_ler

cad = {}
if os.path.exists("work/cnes.json.gz"):
    c = gz_ler("work/cnes.json.gz")
    cad = c.get("e", {})
    print("cadastro CNES:", c.get("base"), len(cad), flush=True)

por_ano = defaultdict(lambda: defaultdict(dict))  # ano -> comp -> lista de linhas
for arq in glob.glob("work/sia/*/*.json.gz"):
    comp = re.search(r"(\d{6})\.json\.gz$", arq).group(1)
    por_ano[int(comp[:4])][comp][arq] = gz_ler(arq)["r"]

indice = {"geradoEm": time.strftime("%Y-%m-%d %H:%M:%S"), "cnes": cad and gz_ler("work/cnes.json.gz").get("base"), "anos": {}}
for ano, comps in sorted(por_ano.items()):
    meses = sorted(comps)
    pos = {c: i for i, c in enumerate(meses)}
    mun = defaultdict(dict)
    ufs_mes = defaultdict(set)
    for comp, arqs in comps.items():
        for arq, linhas in arqs.items():
            ufs_mes[comp].add(arq.split(os.sep)[-2])
            for m6, cnes, proc, q, v in linhas:
                e = mun[m6].get(cnes)
                if e is None:
                    info = cad.get(cnes.zfill(7), ["", "", ""])
                    e = mun[m6][cnes] = {"n": info[0], "t": info[1], "j": info[2], "p": {}, "v": 0.0}
                arr = e["p"].get(proc)
                if arr is None:
                    arr = e["p"][proc] = [0] * len(meses)
                arr[pos[comp]] += q
                e["v"] += v
    pasta = f"dados/estab/{ano}"
    os.makedirs(pasta, exist_ok=True)
    for m6, est in mun.items():
        for e in est.values():
            e["v"] = round(e["v"], 2)
        with open(f"{pasta}/{m6}.json", "w", encoding="utf-8") as f:
            json.dump({"ano": ano, "meses": meses, "e": est}, f, ensure_ascii=False, separators=(",", ":"))
    indice["anos"][str(ano)] = {"meses": meses, "municipios": len(mun), "ufsPorMes": {c: len(u) for c, u in sorted(ufs_mes.items())}}
    print(f"{ano}: {len(meses)} meses, {len(mun)} municípios", flush=True)

with open("dados/estab/indice.json", "w", encoding="utf-8") as f:
    json.dump(indice, f, ensure_ascii=False, indent=1)
