# safeapp-dados

Base de estabelecimentos usada pelo **SafeApp** (Clínica SafeCare): produção ambulatorial do SUS por estabelecimento,
para os procedimentos de feridas e curativos acompanhados pelo app.

## O que a rotina faz

Todo dia 20, a ação **Base de estabelecimentos** (`.github/workflows/estabelecimentos.yml`):

1. baixa do FTP do DATASUS os arquivos de produção ambulatorial (SIA/SUS, arquivos `PA`) de cada UF, mês a mês
   (mês de processamento), e soma a **quantidade e o valor aprovados** por município, estabelecimento (CNES) e procedimento;
2. baixa a base do CNES (`BASE_DE_DADOS_CNES_AAAAMM.ZIP`) para trazer **nome, tipo de unidade e natureza jurídica**
   (no máximo uma vez a cada 25 dias; sem ela, usa os dados abertos do CNES ou os arquivos `ST`);
3. grava um arquivo por município e ano em `dados/estab/<ANO>/<IBGE6>.json` e o índice `dados/estab/indice.json`.

Se o FTP do DATASUS recusar a conexão (ele bloqueia parte dos servidores fora do Brasil), os scripts usam
o espelho público `datasus-ftp-mirror.nyc3.cdn.digitaloceanspaces.com`, atualizado diariamente.

Meses já processados ficam em `work/sia/<UF>/<AAAAMM>.json.gz` e não são baixados de novo.
Para reprocessar, rode a ação manualmente (Actions › Base de estabelecimentos › Run workflow).

## Formato

```json
{"ano": 2025, "meses": ["202501", "..."],
 "e": {"2079798": {"n": "NOME FANTASIA", "t": "02", "j": "1244",
                   "p": {"0401010015": [10, 7, "..."]}, "v": 550.8}}}
```

- `t`: tipo de unidade do CNES (73 = Pronto Atendimento/UPA, 02 = Centro de Saúde/UBS, 05 = Hospital geral…)
- `j`: natureza jurídica (1… administração pública, 2… empresa, 3… sem fins lucrativos)
- `p`: quantidade aprovada por procedimento SIGTAP, um número por mês de `meses`
- `v`: valor aprovado no ano (R$)

Fontes públicas: DATASUS (SIA/SUS e CNES). Os dados podem ser revistos pelo Ministério da Saúde.
