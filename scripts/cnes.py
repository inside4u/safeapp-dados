"""Cadastro dos estabelecimentos (CNES): nome, tipo de unidade e natureza jurídica.
Usa a base completa do CNES (BASE_DE_DADOS_CNES_AAAAMM.ZIP, tabela tbEstabelecimento).
Grava work/cnes.json.gz: {"comp": "AAAAMM", "e": {cnes: [nome, tipo, natureza]}}"""
import csv, io, os, re, sys, tempfile, zipfile
from comum import CNES_DIR, ftp_listar, ftp_baixar, gz_salvar

saida = sys.argv[1] if len(sys.argv) > 1 else "work/cnes.json.gz"
nomes = ftp_listar(CNES_DIR)
bases = sorted(n for n in nomes if re.fullmatch(r"BASE_DE_DADOS_CNES_\d{6}\.ZIP", n, re.I))
print("bases disponíveis:", bases[-3:], flush=True)
if not bases:
    print("nenhuma base do CNES encontrada; os estabelecimentos ficam só com o código", flush=True)
    sys.exit(0)
base = bases[-1]
comp = re.search(r"(\d{6})", base).group(1)
with tempfile.TemporaryDirectory() as tmp:
    zp = ftp_baixar(CNES_DIR, base, os.path.join(tmp, base))
    print("baixado:", base, os.path.getsize(zp) // 1_000_000, "MB", flush=True)
    with zipfile.ZipFile(zp) as z:
        alvo = [n for n in z.namelist() if re.search(r"tbEstabelecimento\d*\.csv$", n, re.I)]
        if not alvo:
            print("tbEstabelecimento não encontrado no zip:", z.namelist()[:20], flush=True)
            sys.exit(0)
        out = {}
        with z.open(alvo[0]) as f:
            leitor = csv.reader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";", quotechar='"')
            cab = [c.strip().upper() for c in next(leitor)]
            ix = {c: i for i, c in enumerate(cab)}
            print("colunas:", cab[:40], flush=True)
            col = lambda *ns: next((ix[n] for n in ns if n in ix), None)
            i_cnes = col("CO_CNES")
            i_nome = col("NO_FANTASIA", "NO_RAZAO_SOCIAL")
            i_razao = col("NO_RAZAO_SOCIAL")
            i_tipo = col("TP_UNIDADE")
            i_nat = col("CO_NATUREZA_JUR", "NU_NATUREZA_JURIDICA", "CO_NATUREZA_ORGANIZACAO")
            for r in leitor:
                try:
                    cnes = r[i_cnes].strip().zfill(7)
                    nome = (r[i_nome] or (r[i_razao] if i_razao is not None else "")).strip()
                    out[cnes] = [nome, r[i_tipo].strip() if i_tipo is not None else "", r[i_nat].strip() if i_nat is not None else ""]
                except Exception:
                    continue
gz_salvar(saida, {"comp": comp, "base": base, "e": out})
print(f"cadastro: {len(out)} estabelecimentos ({base})", flush=True)
