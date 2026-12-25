# Pilhas (Mesa e Dock)

Como no macOS: os arquivos da Mesa agrupados em pilhas e as pastas da Dock (Downloads) abrindo em Leque, Grade
ou Lista.

## Na Mesa
- Clique direito na Mesa ▸ **Usar Pilhas** (ou ⌃⌘0). **Agrupar Pilhas Por** ▸ Tipo, Data da Última Abertura,
  Data de Adição, Data de Modificação, Data de Criação, Etiquetas.
- Tipos: Capturas de Tela, Documentos, Apresentações, Filmes, Imagens, Músicas, PDFs, Planilhas, Outros. Pastas,
  atalhos `.desktop` e arquivos ocultos ficam fora; um arquivo sozinho fica solto (a pilha começa com dois).
- As pilhas ficam numa coluna à direita, em leque (as três folhas de cima, com a miniatura). Clique abre a pilha no
  lugar (os arquivos voltam à grade da Mesa) e outro clique fecha; rolar com dois dedos sobre a pilha folheia as
  miniaturas; clique direito mostra o menu dos arquivos da pilha. Uma captura nova entra em "Capturas de Tela".
- Como funciona: `pilhas_plasma.py` é um extra do `macbook-menus-plasma` (instalado em
  `/usr/local/share/pomar/qml-extras/`) que acrescenta o `MacPilhas.qml` à cópia da Mesa do Plasma e liga o filtro
  do próprio modelo da Mesa (esconder os arquivos das pilhas fechadas). Quem agrupa é o `macbook-pilhas` (Python
  sem Qt, responde em JSON) e ele só responde quando a pasta muda (inotify): nada consulta de tempos em tempos.
  As escolhas ficam na configuração da Mesa (`macPilhas`, `macPilhasAgrupar`).

## Na Dock
- Downloads entra à direita, antes da Lixeira. Clique: **Leque** (arco de ícones com os nomes, e "Abrir no
  Finder/Arquivos" no alto), **Grade** (painel arredondado com rolagem; pastas abrem dentro dele, com ‹ para voltar)
  ou **Lista** (menu com submenus nas pastas). **Automático**: Leque quando cabe, senão Grade.
- Clique direito: Ordenar por (Nome, Data de Adição, Modificação, Criação, Tipo), Exibir como (Pasta, Pilha),
  Visualizar conteúdo como (Leque, Grade, Lista, Automático), Opções ▸ Remover do Dock / Mostrar no Finder,
  Abrir “Downloads”.
- "Exibir como Pilha": o ícone são os três itens mais recentes empilhados; o `macbook-pilha --vigiar` (residente
  sem Qt, inotify) o redesenha quando a pasta muda. Arrastar um item da pilha para outro app leva o arquivo;
  soltar arquivos no ícone os move (mesmo disco) ou copia para a pasta, pelo `kioclient5`.
- Outra pasta: `macbook-pilha --adicionar ~/Documentos`.

## Arquivos
- `pilhas.py` → `/usr/local/bin/macbook-pilhas`; `pilha_dock.py` → `/usr/local/bin/macbook-pilha`
- `MacPilhas.qml`, `pilhas_plasma.py` → `/usr/local/share/pomar/qml-extras/`
- `plank-pilhas.patch`: o patch da Dock (plank-reloaded, sobre o `plank/menus-macos.patch`): clique sem pular e o menu do
  `macbook-pilha` nos lançadores `macbook-pilha-*.desktop`.
- `instalar.sh [usuário]` / `instalar.sh --remover [usuário]`; testes: `python3 teste_pilhas.py`.
