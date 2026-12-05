# Instagram automático da Opera Sistema

Fila de posts que o Claude cria toda semana e o GitHub publica sozinho no horário.

## Como funciona
1. **Toda semana uma tarefa agendada do Claude** lê `plano/linha-editorial.md`, cria os 3 posts da semana
   seguinte (texto + arte) dentro de `fila/` e envia para este repositório.
2. **O GitHub Actions roda `publicador/publicar.py` a cada 15 minutos.** Quando um post chega no horário,
   ele publica pela API oficial do Instagram e grava no `post.json` o status `publicado` e o link do post.
3. **O token do Instagram é renovado sozinho** no dia 1 e 15 de cada mês (`renovar-token.yml`).

## Estrutura de um post
```
fila/2026-12-07_1200_tema/
  post.json   -> publicar_em, legenda, slides da arte, status
  1.jpg 2.jpg -> imagens geradas (1080x1350)
```
Status possíveis: `agendado`, `publicado`, `erro` (falhou 3 vezes; veja o campo `erro`),
`expirado` (passou mais de 24h do horário), `cancelado`.

## Para cancelar ou mudar um post
Abra o `post.json` dele aqui no GitHub (ícone de lápis) e troque `"status": "agendado"` por
`"status": "cancelado"`, ou mude o `publicar_em`. Também dá para pedir ao Claude.

## Rodar na mão
- Gerar artes: `pip install pillow numpy` e `python gerador/gerar_post.py --pendentes`
- Testar sem publicar: `python publicador/publicar.py --simular`
- Publicar agora: aba **Actions** > **Publicar no Instagram** > **Run workflow**

## Secrets necessários (Settings > Secrets and variables > Actions)
- `IG_ACCESS_TOKEN`: token de longa duração da conta do Instagram
- `IG_USER_ID`: opcional (o publicador descobre sozinho)
- `GH_PAT`: token do GitHub com permissão de Secrets neste repositório (para renovar o token do Instagram)

Fontes: Inter (SIL Open Font License, ver `assets/fonts/LICENSE-Inter.txt`).
