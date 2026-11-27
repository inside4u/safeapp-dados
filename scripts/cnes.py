"""Cadastro dos estabelecimentos (CNES): nome, tipo de unidade e natureza jurídica.
Fontes, em ordem:
  1. base completa do CNES no FTP/espelho do DATASUS (BASE_DE_DADOS_CNES_AAAAMM.ZIP, tabela tbEstabelecimento);
  2. dados abertos do Ministério da Saúde (cnes_estabelecimentos.zip);
  3. arquivos ST do CNES por UF (só tipo e natureza; sem nome).
Grava work/cnes.json.gz: {"comp", "base", "e": {cnes: [nome, tipo, natureza]}}"""
import csv, io, os, re, sys, tempfile, time, zipfile
from comum import CNES_DIR, UFS, ftp_listar, ftp_baixar, _http, dbc_para_dbf, dbf_filtrar, dbf_campos, gz_salvar

ABERTOS = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/CNES/cnes_estabelecimentos.zip"
ST_DIR = "/dissemin/publicos/CNES/200508_/Dados/ST"
saida = sys.argv[1] if len(sys.argv) > 1 else "work/cnes.json.gz"


def ler_zip(zp):
    with zipfile.ZipFile(zp) as z:
        csvs = [n for n in z.namelist() if n.lower().endswith(".csv")]
        alvo = [n for n in csvs if re.search(r"tbEstabelecimento\d*\.csv$", n, re.I)] or \
               [n for n in csvs if "estabelec" in n.lower()] or csvs
        if not alvo:
            print("nenhum CSV no zip:", z.namelist()[:20], flush=True)
            return {}
        with z.open(alvo[0]) as f:
            ini = f.read(65536)
        try:
            ini.decode("utf-8"); enc = "utf-8-sig"
        except UnicodeDecodeError:
            enc = "latin-1"
        delim = ";" if ini.count(b";") >= ini.count(b",") else ","
        out = {}
        with z.open(alvo[0]) as f:
            leitor = csv.reader(io.TextIOWrapper(f, encoding=enc, errors="replace", newline=""), delimiter=delim, quotechar='"')
            cab = [c.strip().strip("\ufeff").strip('"').upper() for c in next(leitor)]
            ix = {c: i for i, c in enumerate(cab)}
            print(f"{alvo[0]} ({enc}, '{delim}') colunas:", cab[:40], flush=True)
            col = lambda *ns: next((ix[n] for n in ns if n in ix), None)
            i_cnes = col("CO_CNES", "CNES")
            i_nome = col("NO_FANTASIA", "NOME_FANTASIA", "NO_RAZAO_SOCIAL")
            i_razao = col("NO_RAZAO_SOCIAL", "RAZAO_SOCIAL")
            i_tipo = col("TP_UNIDADE", "CO_TIPO_UNIDADE", "TP_UNID")
            i_nat = col("CO_NATUREZA_JUR", "NU_NATUREZA_JURIDICA", "CO_NATUREZA_ORGANIZACAO", "NAT_JUR")
            if i_cnes is None:
                print("coluna do CNES não encontrada", flush=True)
                return {}
            for r in leitor:
                try:
                    cnes = r[i_cnes].strip().zfill(7)
                    nome = (r[i_nome].strip() if i_nome is not None else "") or (r[i_razao].strip() if i_razao is not None else "")
                    out[cnes] = [nome, r[i_tipo].strip() if i_tipo is not None else "", r[i_nat].strip() if i_nat is not None else ""]
                except Exception:
                    continue
        return out


def via_base(tmp):
    try:
        nomes = ftp_listar(CNES_DIR)
    except Exception as e:
        print("lista do CNES indisponível:", e, flush=True)
        return None
    bases = sorted(n for n in nomes if re.fullmatch(r"BASE_DE_DADOS_CNES_\d{6}\.ZIP", n, re.I))
    print("bases disponíveis:", bases[-3:], flush=True)
    if not bases:
        return None
    base = bases[-1]
    try:
        zp = ftp_baixar(CNES_DIR, base, os.path.join(tmp, base))
    except Exception as e:
        print("falha ao baixar a base:", e, flush=True)
        return None
    print("baixado:", base, os.path.getsize(zp) // 1_000_000, "MB", flush=True)
    e = ler_zip(zp)
    return (re.search(r"(\d{6})", base).group(1), base, e) if e else None


def via_abertos(tmp):
    try:
        zp = _http(ABERTOS, os.path.join(tmp, "abertos.zip"))
    except Exception as e:
        print("dados abertos indisponíveis:", e, flush=True)
        return None
    print("dados abertos:", os.path.getsize(zp) // 1_000_000, "MB", flush=True)
    e = ler_zip(zp)
    return (time.strftime("%Y%m"), "cnes_estabelecimentos.zip (dados abertos)", e) if e else None


def via_st(tmp):
    try:
        nomes = ftp_listar(ST_DIR)
    except Exception as e:
        print("ST indisponível:", e, flush=True)
        return None
    out, comp = {}, ""
    for uf in UFS:
        arqs = sorted(n for n in nomes if re.fullmatch(rf"ST{uf}\d{{4}}\.dbc", n, re.I))
        if not arqs:
            continue
        nome = arqs[-1]
        comp = max(comp, "20" + nome[4:8])
        try:
            dbc = ftp_baixar(ST_DIR, nome, os.path.join(tmp, nome))
            dbf = dbc_para_dbf(dbc, dbc[:-4] + ".dbf")
            campos = dbf_campos(dbf)[3]
            nat = next((c for c in ("NAT_JUR", "NATJUR", "NIV_DEP") if c in campos), None)
            import numpy as np
            n, hlen, rlen, cp = dbf_campos(dbf)
            mm = np.memmap(dbf, dtype=np.uint8, mode="r", offset=hlen, shape=(n, rlen))
            col = lambda c: np.ascontiguousarray(mm[:, cp[c][0]:cp[c][0] + cp[c][1]]).view(f"S{cp[c][1]}").ravel()
            cs, ts = col("CNES"), col("TP_UNID")
            ns = col(nat) if nat else None
            for i in range(n):
                out[cs[i].decode().strip().zfill(7)] = ["", ts[i].decode().strip(), ns[i].decode().strip() if ns is not None else ""]
            del mm
            os.remove(dbc); os.remove(dbf)
            print(f"  {nome}: {n} estabelecimentos", flush=True)
        except Exception as e:
            print(f"  {nome}: falhou ({e})", flush=True)
    return (comp, "arquivos ST do CNES (sem nomes)", out) if out else None


with tempfile.TemporaryDirectory() as tmp:
    res = via_base(tmp) or via_abertos(tmp) or via_st(tmp)
if not res:
    print("nenhuma fonte do cadastro CNES disponível; os estabelecimentos ficam só com o código", flush=True)
    sys.exit(0)
comp, base, e = res
gz_salvar(saida, {"comp": comp, "base": base, "e": e})
com_nome = sum(1 for v in e.values() if v[0])
print(f"cadastro: {len(e)} estabelecimentos, {com_nome} com nome ({base})", flush=True)
