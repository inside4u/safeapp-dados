"""Baixa a produção ambulatorial (SIA/PA) de uma UF e soma, por mês de processamento,
a quantidade e o valor aprovados por município, estabelecimento (CNES) e procedimento.
Grava work/sia/<UF>/<AAAAMM>.json.gz. Meses já processados são pulados (a não ser com --refazer)."""
import argparse, os, re, sys, tempfile, time
from collections import defaultdict
import numpy as np
from comum import SIA_DIR, PROCS, ftp_listar, ftp_baixar, dbc_para_dbf, dbf_filtrar, gz_salvar

ap = argparse.ArgumentParser()
ap.add_argument("--uf", required=True)
ap.add_argument("--anos", default="2024,2025,2026")
ap.add_argument("--meses", default="", help="AAAAMM separados por vírgula; vazio = todos os disponíveis nos anos")
ap.add_argument("--refazer", action="store_true")
ap.add_argument("--saida", default="work/sia")
a = ap.parse_args()

uf = a.uf.upper()
anos = {int(x) for x in a.anos.split(",") if x.strip()}
so_meses = {x.strip() for x in a.meses.split(",") if x.strip()}
pasta_uf = os.path.join(a.saida, uf)

arquivos = ftp_listar(SIA_DIR)
grupos = defaultdict(list)  # AAAAMM -> [arquivos .dbc] (SP, MG e outros vêm divididos em a, b, c…)
for nome in arquivos:
    m = re.fullmatch(r"PA" + uf + r"(\d{2})(\d{2})([a-z]?)\.dbc", nome, re.I)
    if not m:
        continue
    ano, mes = 2000 + int(m.group(1)), int(m.group(2))
    comp = f"{ano}{mes:02d}"
    if ano in anos and (not so_meses or comp in so_meses):
        grupos[comp].append(nome)

print(f"{uf}: {len(grupos)} meses disponíveis nos anos {sorted(anos)}", flush=True)
falhas = []
for comp in sorted(grupos):
    destino = os.path.join(pasta_uf, comp + ".json.gz")
    if os.path.exists(destino) and not a.refazer:
        print(f"  {comp}: já processado", flush=True)
        continue
    t0 = time.time()
    soma = defaultdict(lambda: [0, 0.0])
    linhas = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for nome in sorted(grupos[comp]):
                dbc = ftp_baixar(SIA_DIR, nome, os.path.join(tmp, nome))
                dbf = dbc_para_dbf(dbc, dbc[:-4] + ".dbf")
                os.remove(dbc)
                r = dbf_filtrar(dbf, "PA_PROC_ID", PROCS, ["PA_UFMUN", "PA_CODUNI", "PA_PROC_ID", "PA_QTDAPR", "PA_VALAPR"])
                os.remove(dbf)
                if not len(r["PA_PROC_ID"]):
                    continue
                num = lambda a: np.where(np.char.strip(a) == b"", b"0", np.char.strip(a)).astype(float)
                q, v = num(r["PA_QTDAPR"]), num(r["PA_VALAPR"])
                linhas += len(q)
                for mun, cnes, proc, qq, vv in zip(r["PA_UFMUN"], r["PA_CODUNI"], r["PA_PROC_ID"], q, v):
                    if qq == 0 and vv == 0:
                        continue
                    k = (mun.decode().strip(), cnes.decode().strip(), proc.decode().strip())
                    soma[k][0] += int(qq)
                    soma[k][1] += float(vv)
        gz_salvar(destino, {"comp": comp, "uf": uf, "arquivos": sorted(grupos[comp]),
                            "r": [[k[0], k[1], k[2], s[0], round(s[1], 2)] for k, s in soma.items()]})
        print(f"  {comp}: {linhas} linhas → {len(soma)} combinações em {time.time() - t0:.0f} s", flush=True)
    except Exception as e:
        print(f"  {comp}: ERRO {e}", flush=True)
        falhas.append(comp)

if falhas:
    print(f"{uf}: meses com erro: {falhas}", flush=True)
    sys.exit(1 if len(falhas) == len(grupos) else 0)
