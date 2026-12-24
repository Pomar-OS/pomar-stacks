# Integrar: Pilhas (Mesa e Dock)

O recurso fica em `scripts/remote/arquivos/pilhas/`. Fora dela foram mudados só dois arquivos do pacote `menus/`
(item 1). Abaixo, o que falta fazer nos arquivos compartilhados.

## 1. Já alterado em `arquivos/menus/` (mudanças mínimas, testes do Menu da Mesa: 23/23 OK)

- `menus/macbook-menus-plasma`: aceita **extras**. Cada `.py` em `/usr/local/share/pomar/qml-extras/` (ou em
  `MACBOOK_QML_EXTRAS`) define `TROCAS = {pacote: {arquivo: [(antes, depois)]}}` (`antes=None` cria o arquivo).
  As trocas próprias continuam como antes (tudo ou nada). Os extras vêm depois: um extra que não casar fica de
  fora sozinho, com um aviso. A função `trocar()` foi tirada do laço antigo e o comportamento é o mesmo.
- `menus/menu_mesa.py`: novas opções `--pilhas 0|1` e `--agrupar MODO`. Com `--pilhas`, o item "Usar Pilhas"
  fica ativo (com ✓) e, se as pilhas estiverem ligadas, aparece o submenu "Agrupar Pilhas Por" (Tipo, Data da
  Última Abertura, Data de Adição, Data de Modificação, Data de Criação, Etiquetas). Nesse caso "Limpar" e
  "Limpar Por" somem, como no macOS. Sem `--pilhas`, nada muda. "Editar Widgets…" abre
  `macbook-widgets-mesa --editar` quando ele existe; se não, abre a galeria do Plasma, como antes.
- `menus/teste_menu_mesa.py`: o caso "outras ações da mesa" aceita os dois destinos de "Editar Widgets…", e há um
  caso novo, `usar pilhas e agrupar por`.

## 2. Etapa de instalação (75-macos.sh)

Depois do bloco que instala o `macbook-menus-plasma` e o `macbook-menu-mesa`, e antes de "Aplica agora na
sessão aberta":

```bash
# Pilhas na Mesa (Usar Pilhas, ⌃⌘0) e na Dock (Downloads em Leque/Grade/Lista)
bash "$ARQ/pilhas/instalar.sh" "$DESKTOP_USER" || aviso "pilhas não instaladas"
```

No bloco `--remover`:

```bash
  bash "$ARQ/pilhas/instalar.sh" --remover "$DESKTOP_USER" || true
```

Não precisa de pacote novo: usa `python3`, `python3-pyqt5`, `kioclient5`, `x11-utils` e `qdbus`, que já
estão instalados. O `instalar.sh` roda `macbook-menus-plasma --avisar` de novo, para os extras entrarem na cópia
da Mesa. Se a Mesa já estiver aberta, ela só lê o QML novo depois de reiniciar o plasmashell ou a sessão.

## 3. keyd.conf (opcional)

Na VM, ⌃⌘0 já chegou ao Plasma como Ctrl+Meta+0 **sem** linha nova. O teste foi feito com um teclado virtual
(uinput) passando pelo keyd 2.6. Para deixar isso explícito, como os outros atalhos da camada, acrescente em
`[cmd+control]`, depois de `v = M-v`:

```
0 = C-M-0
```

Essa linha foi conferida com `keyd check` e também funcionou na VM, com uma cópia temporária do arquivo, que
depois foi restaurada.

## 4. Plank (pasta `plank/`)

Em `plank/compilar-plank.sh`, logo depois de `patch -d "$F" -p1 -s < "$PATCH"`:

```bash
# Pilhas na Dock: clique sem pular e o menu do macbook-pilha nos lançadores macbook-pilha-*.desktop
PILHAS=$AQUI/../pilhas/plank-pilhas.patch
[ -f "$PILHAS" ] && patch -d "$F" -p1 -s < "$PILHAS"
```

Troque a linha `ASSINATURA=` por esta, para recompilar quando o patch mudar:

```bash
ASSINATURA="$VERSAO-$DEB $(cat "$PATCH" "$AQUI/../pilhas/plank-pilhas.patch" 2>/dev/null | sha256sum | cut -d' ' -f1)"
```

`plank-pilhas.patch` vale sobre o plank que já recebeu o `menus-macos.patch` (só muda
`lib/Items/ApplicationDockItem.vala`). A compilação foi conferida na VM com
`compilar-plank.sh --so-compilar DIR`. O plank instalado na VM não foi trocado. Sem o patch, a pilha já funciona
pelo clique (o lançador roda `macbook-pilha --dock PASTA`), mas o ícone "pula" e o botão direito mostra o menu
comum do plank.

## 5. Testes (85-testes.sh)

Junto dos outros `teste_app`:

```bash
teste_app "Pilhas"                pilhas/teste_pilhas.py   /usr/local/bin/macbook-pilhas
```

O teste também usa `/usr/local/bin/macbook-pilha`, que fica ao lado. Na VM, contra os programas instalados:
23/23 OK.

Junto dos `chk`:

```bash
chk "Pilhas: na Mesa"   "grep -q 'macbook: pilhas' /usr/local/share/plasma/plasmoids/org.kde.desktopcontainment/contents/ui/FolderViewLayer.qml && test -f /usr/local/share/plasma/plasmoids/org.kde.desktopcontainment/contents/ui/MacPilhas.qml"
chk "Pilhas: ⌃⌘0"       "test -f /usr/local/share/kglobalaccel/macbook-pilhas.desktop"
chk "Pilhas: na Dock"   "ls $UHOME/.config/plank/dock1/launchers/98-pilha-*.dockitem && pgrep -u $DESKTOP_USER -f 'macbook-pilha --vigiar'"
```

## 6. docs/DECISOES.md

```
| 2026-12-24 | Pilhas na Mesa dentro da própria Mesa do Plasma (extra do macbook-menus-plasma + filtro do FolderModel) | Os arquivos soltos continuam sendo os ícones do Plasma (arrastar, renomear, menus); só as pilhas são desenho próprio |
| 2026-12-24 | Agrupamento das pilhas em Python sem Qt, que só responde quando a pasta muda (inotify) | Nada consulta de tempos em tempos; a Mesa fica parada sem mudanças |
| 2026-12-24 | Pilhas da Dock como lançadores do plank + janela própria (Leque, Grade, Lista) | Patch pequeno no plank; o resto é nosso |
```

## 7. Página do app (scripts/publicar/apps.py)

Nova entrada em `APPS`, depois da `pomar-dock`:

```python
    dict(repo='pomar-stacks', nome='Pilhas', en='Stacks', pagina='pilhas',
         papel='Pilhas (Mesa e Dock)', papel_en='Desktop and Dock stacks',
         fontes=['pilhas'], bin='macbook-pilhas', imagens=['pilhas-mesa', 'pilhas-leque', 'pilhas-grade'],
         resumo='Os arquivos da Mesa agrupados em pilhas e as pastas da Dock abrindo em leque, grade ou lista.',
         resumo_en='Desktop files grouped into stacks, and Dock folders that open as a fan, a grid or a list.',
         itens=['Clique direito na Mesa ▸ Usar Pilhas (ou ⌃⌘0); Agrupar Pilhas Por tipo, datas ou etiquetas',
                'Clique abre a pilha no lugar; outro clique fecha; dois dedos sobre a pilha folheiam as miniaturas',
                'Capturas de tela novas entram sozinhas na pilha "Capturas de Tela"',
                'Downloads na Dock em Leque, Grade ou Lista, com Ordenar por, Exibir como Pasta ou Pilha e Mostrar nos Arquivos',
                'Arraste um item da pilha para outro app, ou solte arquivos no ícone para movê-los para a pasta'],
         itens_en=['Right-click the desktop ▸ Use Stacks (or ⌃⌘0); Group Stacks By kind, dates or tags',
                   'Click a stack to expand it in place, click again to collapse; scrub with two fingers to flip through thumbnails',
                   'New screenshots join the "Screenshots" stack automatically',
                   'Downloads in the Dock as a Fan, Grid or List, with Sort By, Display as Folder or Stack, and Show in Files',
                   'Drag an item from a stack into another app, or drop files on the icon to move them into the folder'],
         atalhos=[('⌃⌘0', 'usar pilhas', 'use stacks')]),
```

Imagens (copiar para `docs/imagens/`): a captura das pilhas na Mesa vem de
`/tmp/claude-1000/s/123531634340/scratchpad/pilhas/d4.png` (fechadas) e
`/tmp/claude-1000/s/123531634340/scratchpad/pilhas/d2.png` (Imagens aberta). As da Dock vêm de
`/tmp/claude-1000/s/123531634340/scratchpad/pilhas/leque.png` e
`/tmp/claude-1000/s/123531634340/scratchpad/pilhas/grade.png`. Use as janelas de outros apps só se elas não
atrapalharem.

EQUIVALENCIAS (pt), na tabela "Sistema e apps próprios":

```
| Pilhas na Mesa (Usar Pilhas, ⌃⌘0) | [**Pilhas**](apps/pilhas.md) | agrupar por tipo, datas ou etiquetas |
| Pilhas na Dock (Downloads) | [**Pilhas**](apps/pilhas.md) | Leque, Grade e Lista |
```

EQUIVALENCES (en):

```
| Desktop Stacks (Use Stacks, ⌃⌘0) | [**Pilhas** (Stacks)](apps/pilhas.en.md) | group by kind, dates or tags |
| Dock stacks (Downloads) | [**Pilhas** (Stacks)](apps/pilhas.en.md) | Fan, Grid and List |
```
