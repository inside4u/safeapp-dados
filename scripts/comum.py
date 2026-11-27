"""Funções comuns: FTP do DATASUS, leitura rápida de DBF e os procedimentos do SafeApp."""
import ftplib, gzip, json, os, struct, time
import numpy as np

FTP_HOST = "ftp.datasus.gov.br"
SIA_DIR = "/dissemin/publicos/SIASUS/200801_/Dados"
CNES_DIR = "/cnes"

# os 28 procedimentos acompanhados pelo app (código SIGTAP)
PROCS = ["0401010015", "0301100276", "0301100284", "0415040043", "0415040035", "0303060263", "0413010058",
         "0301100063", "0301010048", "0301010072", "0301010161", "0301010307", "0301010315", "0301040095",
         "0301050074", "0301050155", "0301110018", "0301110026", "0303080027", "0303080116", "0308040015",
         "0413010040", "0701010142", "0701010150", "0701020563", "0303080043", "0303080051", "0303080094"]

UFS = ["AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI",
       "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"]


def ftp_conectar(tentativas=5):
    for t in range(tentativas):
        try:
            f = ftplib.FTP(FTP_HOST, timeout=120)
            f.login()
            return f
        except Exception as e:
            print(f"  FTP indisponível ({e}); nova tentativa em {20 * (t + 1)} s", flush=True)
            time.sleep(20 * (t + 1))
    raise RuntimeError("não consegui conectar ao FTP do DATASUS")


def ftp_listar(pasta):
    f = ftp_conectar()
    try:
        f.cwd(pasta)
        return f.nlst()
    finally:
        try: f.quit()
        except Exception: pass


def ftp_baixar(pasta, nome, destino, tentativas=4):
    for t in range(tentativas):
        f = ftp_conectar()
        try:
            f.cwd(pasta)
            with open(destino, "wb") as out:
                f.retrbinary("RETR " + nome, out.write, blocksize=1 << 20)
            return destino
        except Exception as e:
            print(f"  falha ao baixar {nome} ({e}); tentando de novo", flush=True)
            time.sleep(15 * (t + 1))
        finally:
            try: f.quit()
            except Exception: pass
    raise RuntimeError("não consegui baixar " + nome)


def dbc_para_dbf(dbc, dbf):
    import pyreaddbc
    pyreaddbc.dbc2dbf(dbc, dbf)
    return dbf


def dbf_campos(caminho):
    """Lê o cabeçalho do DBF: número de registros, tamanho do cabeçalho e do registro, e os campos (nome, início, tamanho)."""
    with open(caminho, "rb") as f:
        h = f.read(32)
        n = struct.unpack("<I", h[4:8])[0]
        hlen = struct.unpack("<H", h[8:10])[0]
        rlen = struct.unpack("<H", h[10:12])[0]
        campos, ini = {}, 1
        while True:
            d = f.read(32)
            if not d or d[0] == 0x0D:
                break
            nome = d[:11].split(b"\0")[0].decode("ascii", "ignore").strip().upper()
            tam = d[16]
            campos[nome] = (ini, tam)
            ini += tam
    tam_arq = os.path.getsize(caminho)
    n = min(n, max(0, (tam_arq - hlen) // rlen))
    return n, hlen, rlen, campos


def dbf_filtrar(caminho, campo_filtro, valores, campos_saida, bloco=2_000_000):
    """Percorre o DBF em blocos (numpy) e devolve, para os registros cujo campo_filtro está em `valores`,
    um dicionário {campo: array de bytes}. Muito mais rápido que ler registro a registro."""
    n, hlen, rlen, campos = dbf_campos(caminho)
    for c in [campo_filtro] + campos_saida:
        if c not in campos:
            raise KeyError(f"campo {c} não existe em {os.path.basename(caminho)}: {sorted(campos)}")
    mm = np.memmap(caminho, dtype=np.uint8, mode="r", offset=hlen, shape=(n, rlen))
    o, l = campos[campo_filtro]
    alvo = np.array([v.encode().ljust(l)[:l] for v in valores], dtype=f"S{l}")
    saida = {c: [] for c in campos_saida}
    for s in range(0, n, bloco):
        blk = mm[s:s + bloco]
        chave = np.ascontiguousarray(blk[:, o:o + l]).view(f"S{l}").ravel()
        sel = np.isin(chave, alvo) & (blk[:, 0] != 0x2A)  # 0x2A = registro apagado
        idx = np.nonzero(sel)[0]
        if not len(idx):
            continue
        sub = blk[idx]
        for c in campos_saida:
            oc, lc = campos[c]
            saida[c].append(np.ascontiguousarray(sub[:, oc:oc + lc]).view(f"S{lc}").ravel())
    del mm
    return {c: (np.concatenate(v) if v else np.array([], dtype="S1")) for c, v in saida.items()}


def gz_salvar(caminho, obj):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with gzip.open(caminho, "wt", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def gz_ler(caminho):
    with gzip.open(caminho, "rt", encoding="utf-8") as f:
        return json.load(f)
