🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Pilhas

Os arquivos da Mesa agrupados em pilhas e as pastas da Dock abrindo em leque, grade ou lista.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Pilhas](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/pilhas-mesa.webp)

## O que faz

- Clique direito na Mesa ▸ Usar Pilhas (ou ⌃⌘0); Agrupar Pilhas Por tipo, datas ou etiquetas
- Clique abre a pilha no lugar; outro clique fecha; dois dedos sobre a pilha folheiam as miniaturas
- Capturas de tela novas entram sozinhas na pilha "Capturas de Tela"
- Downloads na Dock em Leque, Grade ou Lista, com Ordenar por, Exibir como Pasta ou Pilha e Mostrar nos Arquivos
- Arraste um item da pilha para outro app, ou solte arquivos no ícone para movê-los para a pasta

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌃⌘0 | usar pilhas |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

