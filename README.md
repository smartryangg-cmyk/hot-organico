# instadl

Ferramenta de linha de comando que baixa o conteúdo de um perfil do Instagram:
publicações, reels, IGTV, stories, destaques, publicações marcadas, foto de
perfil e os metadados de cada item.

O download é **retomável**: rodar de novo no mesmo diretório baixa só o que
faltava, porque um índice em JSON registra o que já veio.

## Instalação

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Requer Python 3.9 ou mais novo. A única dependência é o
[instaloader](https://instaloader.github.io/), que cuida da conversa com a API
web do Instagram.

## Uso

```bash
instadl nome_do_perfil                        # publicações + foto de perfil
instadl nome_do_perfil --tudo --login voce    # tudo que a sua conta enxerga
instadl nome_do_perfil --stories --destaques --login voce
instadl nome_do_perfil --desde 2024-01-01 --limite 50
instadl nome_do_perfil --simular              # mostra o que faria, sem baixar
```

Também funciona como módulo: `python -m instadl nome_do_perfil`.

O perfil pode ser passado como `perfil`, `@perfil` ou a URL completa.

### Seções

| Flag | O que baixa | Precisa de login |
| --- | --- | --- |
| `--posts` | publicações do feed (padrão) | não, se o perfil for público |
| `--reels` | aba de reels | não |
| `--igtv` | vídeos do IGTV | não |
| `--stories` | stories das últimas 24h | sim |
| `--destaques` | stories em destaque | sim |
| `--marcados` | publicações em que o perfil foi marcado | sim |
| `--foto-perfil` | foto de perfil em alta resolução (padrão) | não |
| `--tudo` | todas as seções acima | sim, na prática |

Pedir qualquer seção explicitamente desliga as outras. Cada flag tem a versão
negativa (`--sem-posts`, `--sem-reels`, …), útil junto com `--tudo`.

Seções que exigem login viram aviso e são puladas quando `--login` não é usado,
em vez de derrubar a execução.

### Opções úteis

- `-o, --saida DIR` — diretório de saída (padrão `downloads/`).
- `--desde` / `--ate AAAA-MM-DD` — recorte por data de publicação.
- `--limite N` — no máximo N itens novos por seção.
- `--sem-videos`, `--miniaturas`, `--comentarios`, `--geotags` — o que salvar de
  cada item. Comentários deixam o download bem mais lento.
- `--sem-legendas`, `--sem-metadados` — dispensa o `.txt` da legenda e o `.json`
  de cada item.
- `--intervalo SEGUNDOS` — intervalo mínimo entre requisições (padrão 1.5).
  Aumente se o Instagram começar a limitar.
- `--refazer` — ignora o índice e rebaixa tudo.
- `--relatorio arquivo.json` — resumo da execução em JSON.
- `--silencioso` — sem progresso no stderr.

## Login

```bash
export INSTADL_PASSWORD='sua-senha'
instadl nome_do_perfil --tudo --login seu_usuario
```

Sem a variável de ambiente, a senha é pedida no terminal. A senha **não** é
gravada em disco: só o cookie de sessão devolvido pelo Instagram, em
`~/.config/instadl/session-USUARIO` e com permissão de leitura apenas para o seu
usuário. As execuções seguintes reaproveitam esse arquivo e não pedem senha.
Verificação em duas etapas funciona em terminal interativo.

Login também é o que dá acesso a perfis privados — desde que a conta usada já
siga o perfil. A ferramenta não contorna privacidade: perfil privado que você
não segue termina com erro.

## Estrutura de saída

```
downloads/nome_do_perfil/
├── perfil.json                 # bio, contadores, id, data da captura
├── instadl-manifest.json       # índice do que já foi baixado
├── perfil/                     # foto de perfil
├── posts/
│   ├── 2024-05-03_18-20-11_UTC.jpg
│   ├── 2024-05-03_18-20-11_UTC.txt      # legenda
│   └── 2024-05-03_18-20-11_UTC.json     # metadados
├── reels/
├── igtv/
├── stories/
├── destaques/<nome_do_destaque>/
└── marcados/
```

Um reel que já veio pelo feed não é baixado de novo na aba de reels: a
deduplicação usa o código curto da publicação.

## Limites e erros

O Instagram limita requisições por janela de tempo. A ferramenta respeita esse
limite e ainda espera `--intervalo` segundos entre requisições. Se mesmo assim
levar um bloqueio temporário, ela para com uma mensagem clara — o progresso está
salvo, basta rodar de novo mais tarde, de preferência com `--intervalo` maior.

Códigos de saída:

| Código | Significado |
| --- | --- |
| 0 | tudo certo |
| 1 | erro genérico, ou algum item falhou |
| 2 | argumentos inválidos |
| 3 | perfil não existe |
| 4 | perfil privado ou conteúdo sem acesso |
| 5 | falha de login |
| 6 | bloqueio temporário por excesso de requisições |
| 130 | interrompido com Ctrl+C (progresso salvo) |

## Testes

```bash
pip install -e '.[dev]'
pytest
```

Os testes rodam offline: usam perfis e publicações falsos, sem tocar na rede.

## Uso responsável

Use em perfis públicos, no seu próprio perfil ou com autorização de quem
publicou. Baixar e redistribuir conteúdo de terceiros pode violar os Termos de
Uso do Instagram e a lei de direitos autorais, e automação agressiva pode levar
ao bloqueio da conta usada no login. A responsabilidade pelo uso é de quem roda
a ferramenta.
